
import logging
import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "pipeline.log"

load_dotenv(PROJECT_ROOT / ".env")

CSV_PATH = Path(
    os.getenv(
        "CSV_PATH",
        str(PROJECT_ROOT / "data" / "processed" / "retail_cleaned.csv"),
    )
)

BUSINESS_COLUMNS = [
    "invoice_no",
    "stock_code",
    "description",
    "quantity",
    "invoice_date",
    "unit_price",
    "customer_id",
    "country",
    "is_cancellation",
    "has_missing_customer_id",
    "has_missing_description",
    "has_non_positive_quantity",
    "has_non_positive_unit_price",
    "line_amount",
]

ALL_COLUMNS = ["source_record_id"] + BUSINESS_COLUMNS

COLUMN_MAPPING = {
    "InvoiceNo": "invoice_no",
    "StockCode": "stock_code",
    "Description": "description",
    "Quantity": "quantity",
    "InvoiceDate": "invoice_date",
    "UnitPrice": "unit_price",
    "CustomerID": "customer_id",
    "Country": "country",
    "IsCancellation": "is_cancellation",
    "HasMissingCustomerID": "has_missing_customer_id",
    "HasMissingDescription": "has_missing_description",
    "HasNonPositiveQuantity": "has_non_positive_quantity",
    "HasNonPositiveUnitPrice": "has_non_positive_unit_price",
    "LineAmount": "line_amount",
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)


def get_connection():
    """Connect only to the explicitly permitted test database."""

    database_name = os.getenv("PIPELINE_DB_NAME")

    if not database_name:
        raise ValueError(
            "PIPELINE_DB_NAME is not set. Set it explicitly before running."
        )

    if database_name != "retail_analytics_test":
        raise ValueError(
            "Safety stop: this loader is restricted to "
            "'retail_analytics_test'. Production loading is disabled."
        )

    required = ["DB_HOST", "DB_USER", "DB_PASSWORD"]
    missing = [name for name in required if not os.getenv(name)]

    if missing:
        raise ValueError(
            f"Missing database settings in .env: {', '.join(missing)}"
        )

    conn = psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=database_name,
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )

    if conn.info.dbname != "retail_analytics_test":
        conn.close()
        raise RuntimeError(
            "Connected database verification failed. "
            "Only retail_analytics_test is permitted."
        )

    return conn


def main():

    if not CSV_PATH.is_file():
        raise FileNotFoundError(f"Input CSV not found: {CSV_PATH}")

    logger.info("Incremental pipeline started.")
    logger.info("Target database: retail_analytics_test")
    logger.info("Reading CSV: %s", CSV_PATH)

    df = pd.read_csv(CSV_PATH)
    df = df.rename(columns=COLUMN_MAPPING)

    missing = set(ALL_COLUMNS) - set(df.columns)

    if missing:
        raise ValueError(f"CSV missing columns: {sorted(missing)}")

    df = df[ALL_COLUMNS].copy()

    if df["source_record_id"].isna().any():
        raise ValueError("CSV contains missing source IDs.")

    df["source_record_id"] = (
        df["source_record_id"].astype(str).str.strip()
    )

    if (df["source_record_id"] == "").any():
        raise ValueError("CSV contains blank source IDs.")

    if df["source_record_id"].duplicated().any():
        duplicates = df.loc[
            df["source_record_id"].duplicated(keep=False),
            "source_record_id",
        ].head(10).tolist()

        raise ValueError(
            f"CSV contains duplicate source IDs, e.g. {duplicates}"
        )

    df["customer_id"] = pd.to_numeric(
        df["customer_id"], errors="coerce"
    ).astype("Int64")

    df["invoice_date"] = pd.to_datetime(
        df["invoice_date"], errors="raise"
    )

    expected_rows = len(df)
    logger.info("CSV rows: %s", f"{expected_rows:,}")

    # Convert pandas missing values into Python None.
    df = df.astype(object).where(pd.notna(df), None)

    records = list(df.itertuples(index=False, name=None))

    inserted = updated = skipped = total = 0

    with get_connection() as conn:
        with conn.cursor() as cur:

            # Serialize concurrent writers.
            cur.execute("""
                LOCK TABLE public.retail_transactions
                IN SHARE ROW EXCLUSIVE MODE;
            """)

            # Create temporary staging table.
            cur.execute("""
                CREATE TEMP TABLE retail_transactions_staging (
                    LIKE public.retail_transactions
                    INCLUDING DEFAULTS
                    INCLUDING CONSTRAINTS
                ) ON COMMIT DROP;
            """)

            cur.execute("""
                ALTER TABLE retail_transactions_staging
                DROP COLUMN transaction_id;
            """)

            copy_columns = ", ".join(ALL_COLUMNS)

            with cur.copy(
                f"COPY retail_transactions_staging "
                f"({copy_columns}) FROM STDIN"
            ) as copy:

                for record in records:
                    copy.write_row(record)

            # Validate staging data.
            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_record_id),
                    COUNT(source_record_id)
                FROM retail_transactions_staging;
            """)

            staged_rows, unique_staged, populated_staged = cur.fetchone()

            if staged_rows != expected_rows:
                raise ValueError(
                    f"Staging count mismatch: "
                    f"{staged_rows} vs {expected_rows}"
                )

            if (
                unique_staged != staged_rows
                or populated_staged != staged_rows
            ):
                raise ValueError(
                    "Staging contains duplicate, null, "
                    "or missing source IDs."
                )

            # Classify incoming records.
            comparison = ", ".join(
                f"target.{column}" for column in BUSINESS_COLUMNS
            )

            staged_comparison = ", ".join(
                f"staging.{column}" for column in BUSINESS_COLUMNS
            )

            cur.execute(f"""
                SELECT
                    COUNT(*) FILTER (
                        WHERE target.source_record_id IS NULL
                    ),
                    COUNT(*) FILTER (
                        WHERE target.source_record_id IS NOT NULL
                        AND ROW({comparison})
                            IS DISTINCT FROM ROW({staged_comparison})
                    ),
                    COUNT(*) FILTER (
                        WHERE target.source_record_id IS NOT NULL
                        AND ROW({comparison})
                            IS NOT DISTINCT FROM ROW({staged_comparison})
                    )
                FROM retail_transactions_staging AS staging
                LEFT JOIN public.retail_transactions AS target
                    ON target.source_record_id = staging.source_record_id;
            """)

            inserted, updated, skipped = cur.fetchone()

            # Ensure classification accounts for every staged record.
            if inserted + updated + skipped != staged_rows:
                raise ValueError(
                    "Classification count mismatch: "
                    f"inserted={inserted}, "
                    f"updated={updated}, "
                    f"skipped={skipped}, "
                    f"staged={staged_rows}"
                )

            # Build incremental upsert.
            update_assignments = ", ".join(
                f"{column} = EXCLUDED.{column}"
                for column in BUSINESS_COLUMNS
            )

            target_comparison = ", ".join(
                f"public.retail_transactions.{column}"
                for column in BUSINESS_COLUMNS
            )

            excluded_comparison = ", ".join(
                f"EXCLUDED.{column}"
                for column in BUSINESS_COLUMNS
            )

            cur.execute(f"""
                INSERT INTO public.retail_transactions (
                    {", ".join(ALL_COLUMNS)}
                )
                SELECT {", ".join(ALL_COLUMNS)}
                FROM retail_transactions_staging

                ON CONFLICT (source_record_id)
                DO UPDATE SET
                    {update_assignments}

                WHERE ROW({target_comparison})
                    IS DISTINCT FROM ROW({excluded_comparison});
            """)

            # Validate final target.
            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(source_record_id),
                    COUNT(DISTINCT source_record_id)
                FROM public.retail_transactions;
            """)

            total, populated, unique_ids = cur.fetchone()

            if populated != total or unique_ids != total:
                raise ValueError(
                    "Target source ID integrity validation failed."
                )

            if total < staged_rows:
                raise ValueError(
                    f"Target has {total} records, "
                    f"but staging contains {staged_rows} records."
                )

            # Confirm staged records match their target records.
            cur.execute(f"""
                SELECT COUNT(*)
                FROM retail_transactions_staging AS staging
                JOIN public.retail_transactions AS target
                    ON target.source_record_id = staging.source_record_id
                WHERE ROW(
                    {", ".join(f"target.{c}" for c in BUSINESS_COLUMNS)}
                ) IS DISTINCT FROM ROW(
                    {", ".join(f"staging.{c}" for c in BUSINESS_COLUMNS)}
                );
            """)

            mismatches = cur.fetchone()[0]

            if mismatches:
                raise ValueError(
                    f"{mismatches} staged records "
                    "do not match the target."
                )

    # The transaction commits only after all validations succeed.
    logger.info("Incremental load completed successfully.")
    logger.info("Inserted: %s", f"{inserted:,}")
    logger.info("Updated: %s", f"{updated:,}")
    logger.info("Skipped: %s", f"{skipped:,}")
    logger.info("Total target records: %s", f"{total:,}")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("Incremental pipeline failed.")
        raise
