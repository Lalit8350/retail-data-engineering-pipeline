
import logging
import os
import re
import time
from pathlib import Path
from decimal import Decimal

import pandas as pd
import psycopg
from dotenv import load_dotenv


# ==================================================
# 1. PROJECT CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "pipeline.log"

load_dotenv(PROJECT_ROOT / ".env")


TEST_DATABASE = "retail_analytics_test"

INTEGRATION_DATABASE = "retail_analytics_integration"

ALLOWED_DATABASES = {
    TEST_DATABASE,
    INTEGRATION_DATABASE,
}

TEST_CSV = (
    PROJECT_ROOT / "data" / "test" / "retail_test.csv"
)

FULL_CSV = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "retail_cleaned.csv"
)

INTEGRATION_FIXTURE = (
    PROJECT_ROOT
    / "data"
    / "test"
    / "retail_integration_batch.csv"
)

CSV_PATH = Path(
    os.getenv("CSV_PATH", str(FULL_CSV))
)

EXPECTED_FULL_ROWS = 536_641


# ==================================================
# 2. COLUMN CONFIGURATION
# ==================================================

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

ALL_COLUMNS = [
    "source_record_id"
] + BUSINESS_COLUMNS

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

BOOLEAN_COLUMNS = [
    "is_cancellation",
    "has_missing_customer_id",
    "has_missing_description",
    "has_non_positive_quantity",
    "has_non_positive_unit_price",
]


# ==================================================
# 3. LOGGING CONFIGURATION
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_FILE,
            encoding="utf-8",
        ),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)


# ==================================================
# 4. DATABASE SAFETY
# ==================================================

def get_database_name():
    """Return only an explicitly permitted database."""

    database_name = os.getenv("PIPELINE_DB_NAME")

    if not database_name:
        raise ValueError(
            "PIPELINE_DB_NAME is not set. "
            "Set it explicitly before running."
        )

    if database_name not in ALLOWED_DATABASES:
        raise ValueError(
            "Safety stop: database is not permitted. "
            "Production loading is disabled."
        )

    return database_name


def validate_input_path(database_name, csv_path):
    """Restrict input files according to the target database."""

    resolved_path = csv_path.resolve()

    if database_name == TEST_DATABASE:

        allowed_paths = {
            TEST_CSV.resolve(),
        }

    elif database_name == INTEGRATION_DATABASE:

        allowed_paths = {
            FULL_CSV.resolve(),
            INTEGRATION_FIXTURE.resolve(),
        }

    else:
        raise ValueError(
            "Safety stop: database is not permitted."
        )

    if resolved_path not in allowed_paths:
        raise ValueError(
            "Safety stop: CSV path is not permitted "
            f"for database '{database_name}'."
        )


def get_connection():
    """Connect only to an explicitly permitted database."""

    database_name = get_database_name()

    required = [
        "DB_HOST",
        "DB_USER",
        "DB_PASSWORD",
    ]

    missing = [
        name
        for name in required
        if not os.getenv(name)
    ]

    if missing:
        raise ValueError(
            "Missing database settings in .env: "
            f"{', '.join(missing)}"
        )

    conn = psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=database_name,
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )

    if conn.info.dbname != database_name:

        conn.close()

        raise RuntimeError(
            "Connected database verification failed. "
            f"Expected '{database_name}'."
        )

    return conn


# ==================================================
# 5. DATA TYPE VALIDATION
# ==================================================

def parse_customer_id(value):
    """Preserve missing IDs and reject malformed IDs."""

    value = str(value).strip()

    if value == "":
        return None

    if not re.fullmatch(
        r"[0-9]+(?:\.0+)?",
        value,
    ):
        raise ValueError(
            f"Invalid customer ID: {value!r}"
        )

    customer_id = int(Decimal(value))

    if customer_id > 9_223_372_036_854_775_807:
        raise ValueError(
            "Customer ID exceeds PostgreSQL BIGINT range."
        )

    return customer_id


def parse_boolean(value):
    """Convert supported boolean strings into Python bool."""

    normalized = str(value).strip().lower()

    if normalized in {"true", "t", "1"}:
        return True

    if normalized in {"false", "f", "0"}:
        return False

    raise ValueError(
        f"Invalid boolean value: {value!r}"
    )


def parse_quantity(value):
    """Validate an integer quantity."""

    value = str(value).strip()

    if not re.fullmatch(r"[+-]?[0-9]+", value):
        raise ValueError(
            f"Invalid quantity: {value!r}"
        )

    quantity = int(value)

    if not -2_147_483_648 <= quantity <= 2_147_483_647:
        raise ValueError(
            "Quantity exceeds PostgreSQL INTEGER range."
        )

    return quantity


def parse_decimal(value, precision):
    """Validate numeric values without silent rounding."""

    try:
        number = Decimal(str(value).strip())

    except Exception as exc:
        raise ValueError(
            f"Invalid decimal value: {value!r}"
        ) from exc

    if not number.is_finite():
        raise ValueError(
            f"Non-finite decimal value: {value!r}"
        )

    limit = Decimal(10) ** (precision - 4)

    if abs(number) >= limit:
        raise ValueError(
            f"Decimal exceeds NUMERIC({precision},4) range."
        )

    rounded = number.quantize(Decimal("0.0001"))

    # Allow tiny floating-point representation artifacts
    # originating from the existing cleaning pipeline.
    if abs(number - rounded) > Decimal("0.00000001"):
        raise ValueError(
            f"Unexpected decimal precision: {value!r}"
        )

    return rounded


# ==================================================
# 6. CSV VALIDATION AND PREPARATION
# ==================================================

def prepare_dataframe(csv_path, database_name):

    df = pd.read_csv(
        csv_path,
        dtype=str,
        keep_default_na=False,
    )

    df = df.rename(columns=COLUMN_MAPPING)

    missing = set(ALL_COLUMNS) - set(df.columns)

    if missing:
        raise ValueError(
            f"CSV missing columns: {sorted(missing)}"
        )

    if df.columns.duplicated().any():
        raise ValueError(
            "CSV contains duplicate column names."
        )

    if df.empty:
        raise ValueError(
            "CSV contains no records."
        )

    df = df[ALL_COLUMNS].copy()

    # Empty CSV fields represent missing source IDs.
    if (
        df["source_record_id"].isna().any()
        or df["source_record_id"].eq("").any()
    ):
        raise ValueError(
            "CSV contains missing source IDs."
        )

    df["source_record_id"] = (
        df["source_record_id"].str.strip()
    )

    if df["source_record_id"].eq("").any():
        raise ValueError(
            "CSV contains blank source IDs."
        )

    if df["source_record_id"].duplicated().any():

        duplicates = df.loc[
            df["source_record_id"].duplicated(
                keep=False
            ),
            "source_record_id",
        ].head(10).tolist()

        raise ValueError(
            "CSV contains duplicate source IDs, "
            f"e.g. {duplicates}"
        )

    # Enforce separate source ID namespaces.
    if database_name == TEST_DATABASE:

        pattern = r"TEST[0-9]{6}"

    elif database_name == INTEGRATION_DATABASE:

        pattern = r"SRC[0-9]{6}"

    else:
        raise ValueError(
            "Safety stop: database is not permitted."
        )

    if not df["source_record_id"].str.fullmatch(
        pattern
    ).all():

        raise ValueError(
            "Safety stop: source ID format does not "
            "match the target database."
        )

    # Validate the immutable full-dataset snapshot.
    if csv_path.resolve() == FULL_CSV.resolve():

        if len(df) != EXPECTED_FULL_ROWS:
            raise ValueError(
                "Full dataset row count mismatch: "
                f"{len(df):,} vs {EXPECTED_FULL_ROWS:,}"
            )

        expected_ids = {
            f"SRC{number:06d}"
            for number in range(
                1,
                EXPECTED_FULL_ROWS + 1,
            )
        }

        if set(df["source_record_id"]) != expected_ids:
            raise ValueError(
                "Full dataset source ID range mismatch."
            )

    # Validate text lengths against PostgreSQL schema.
    for column, maximum in {
        "invoice_no": 20,
        "stock_code": 30,
        "source_record_id": 20,
    }.items():

        if df[column].str.len().gt(maximum).any():
            raise ValueError(
                f"{column} exceeds maximum length "
                f"of {maximum}."
            )

    # Convert customer IDs without silently coercing errors.
    df["customer_id"] = pd.Series(
        [
            parse_customer_id(value)
            for value in df["customer_id"]
        ],
        index=df.index,
        dtype=object,
    )

    # Use the observed dataset timestamp format.
    df["invoice_date"] = pd.to_datetime(
        df["invoice_date"],
        format="%Y-%m-%d %H:%M:%S",
        errors="raise",
    )

    if df["invoice_date"].isna().any():
        raise ValueError(
            "CSV contains missing invoice dates."
        )

    df["quantity"] = df["quantity"].map(
        parse_quantity
    )

    df["unit_price"] = df["unit_price"].map(
        lambda value: parse_decimal(value, 12)
    )

    df["line_amount"] = df["line_amount"].map(
        lambda value: parse_decimal(value, 18)
    )

    for column in BOOLEAN_COLUMNS:

        df[column] = df[column].map(
            parse_boolean
        )

    # Preserve non-empty text exactly.
    # Convert empty text fields into SQL NULL.
    for column in [
        "invoice_no",
        "stock_code",
        "description",
        "country",
    ]:

        df[column] = df[column].replace(
            "",
            None,
        )

    # Convert pandas missing values into Python None.
    df = df.astype(object).where(
        pd.notna(df),
        None,
    )

    return df


# ==================================================
# 7. INCREMENTAL LOADING PIPELINE
# ==================================================

def main():

    pipeline_started = time.perf_counter()

    database_name = get_database_name()

    if not CSV_PATH.is_file():
        raise FileNotFoundError(
            f"Input CSV not found: {CSV_PATH}"
        )

    validate_input_path(
        database_name,
        CSV_PATH,
    )

    logger.info(
        "Incremental pipeline started."
    )

    logger.info(
        "Target database: %s",
        database_name,
    )

    logger.info(
        "Reading CSV: %s",
        CSV_PATH,
    )

    # ----------------------------------------------
    # Prepare and validate input data.
    # ----------------------------------------------

    preparation_started = time.perf_counter()

    df = prepare_dataframe(
        CSV_PATH,
        database_name,
    )

    expected_rows = len(df)

    preparation_seconds = (
        time.perf_counter() - preparation_started
    )

    logger.info(
        "CSV rows: %s",
        f"{expected_rows:,}",
    )

    logger.info(
        "CSV preparation time: %.2f seconds",
        preparation_seconds,
    )

    inserted = updated = skipped = total = 0

    database_started = time.perf_counter()

    # ----------------------------------------------
    # Execute a single database transaction.
    # ----------------------------------------------

    with get_connection() as conn:

        with conn.cursor() as cur:

            # Serialize concurrent writers.
            cur.execute("""
                LOCK TABLE public.retail_transactions
                IN SHARE ROW EXCLUSIVE MODE;
            """)

            # Create a temporary staging table.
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

            # --------------------------------------
            # Bulk load using PostgreSQL COPY.
            # --------------------------------------

            copy_started = time.perf_counter()

            with cur.copy(
                f"COPY retail_transactions_staging "
                f"({copy_columns}) FROM STDIN"
            ) as copy:

                # Iterate directly instead of creating
                # an additional list of all records.
                for record in df.itertuples(
                    index=False,
                    name=None,
                ):

                    copy.write_row(record)

            copy_seconds = (
                time.perf_counter() - copy_started
            )

            logger.info(
                "COPY completed in %.2f seconds",
                copy_seconds,
            )

            # --------------------------------------
            # Validate staging records.
            # --------------------------------------

            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_record_id),
                    COUNT(source_record_id)
                FROM retail_transactions_staging;
            """)

            (
                staged_rows,
                unique_staged,
                populated_staged,
            ) = cur.fetchone()

            if staged_rows != expected_rows:
                raise ValueError(
                    "Staging count mismatch: "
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

            # --------------------------------------
            # Classify incoming records.
            # --------------------------------------

            comparison = ", ".join(
                f"target.{column}"
                for column in BUSINESS_COLUMNS
            )

            staged_comparison = ", ".join(
                f"staging.{column}"
                for column in BUSINESS_COLUMNS
            )

            cur.execute(f"""
                SELECT
                    COUNT(*) FILTER (
                        WHERE target.source_record_id IS NULL
                    ),
                    COUNT(*) FILTER (
                        WHERE target.source_record_id IS NOT NULL
                        AND ROW({comparison})
                            IS DISTINCT FROM
                            ROW({staged_comparison})
                    ),
                    COUNT(*) FILTER (
                        WHERE target.source_record_id IS NOT NULL
                        AND ROW({comparison})
                            IS NOT DISTINCT FROM
                            ROW({staged_comparison})
                    )
                FROM retail_transactions_staging AS staging
                LEFT JOIN public.retail_transactions AS target
                    ON target.source_record_id =
                       staging.source_record_id;
            """)

            inserted, updated, skipped = cur.fetchone()

            if inserted + updated + skipped != staged_rows:
                raise ValueError(
                    "Classification count mismatch: "
                    f"inserted={inserted}, "
                    f"updated={updated}, "
                    f"skipped={skipped}, "
                    f"staged={staged_rows}"
                )

            # --------------------------------------
            # Build incremental UPSERT.
            # --------------------------------------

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

            upsert_started = time.perf_counter()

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
                    IS DISTINCT FROM
                    ROW({excluded_comparison});
            """)

            upsert_seconds = (
                time.perf_counter() - upsert_started
            )

            logger.info(
                "UPSERT completed in %.2f seconds",
                upsert_seconds,
            )

            # --------------------------------------
            # Validate final target integrity.
            # --------------------------------------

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
                    "Target source ID integrity "
                    "validation failed."
                )

            if total < staged_rows:
                raise ValueError(
                    f"Target has {total} records, "
                    f"but staging contains "
                    f"{staged_rows} records."
                )

            # --------------------------------------
            # Detect missing AND mismatched records.
            # --------------------------------------

            cur.execute(f"""
                SELECT COUNT(*)
                FROM retail_transactions_staging AS staging
                LEFT JOIN public.retail_transactions AS target
                    ON target.source_record_id =
                       staging.source_record_id

                WHERE target.source_record_id IS NULL

                OR ROW(
                    {comparison}
                ) IS DISTINCT FROM ROW(
                    {staged_comparison}
                );
            """)

            mismatches = cur.fetchone()[0]

            if mismatches:
                raise ValueError(
                    f"{mismatches} staged records "
                    "do not match the target."
                )

    # Commit occurs only after successful validation.

    database_seconds = (
        time.perf_counter() - database_started
    )

    total_seconds = (
        time.perf_counter() - pipeline_started
    )

    throughput = (
        expected_rows / total_seconds
        if total_seconds > 0
        else 0
    )

    logger.info(
        "Incremental load completed successfully."
    )

    logger.info(
        "Inserted: %s",
        f"{inserted:,}",
    )

    logger.info(
        "Updated: %s",
        f"{updated:,}",
    )

    logger.info(
        "Skipped: %s",
        f"{skipped:,}",
    )

    logger.info(
        "Total target records: %s",
        f"{total:,}",
    )

    logger.info(
        "Database transaction time: %.2f seconds",
        database_seconds,
    )

    logger.info(
        "Total pipeline time: %.2f seconds",
        total_seconds,
    )

    logger.info(
        "Processing throughput: %.2f records/second",
        throughput,
    )


# ==================================================
# 8. SCRIPT ENTRY POINT
# ==================================================

if __name__ == "__main__":

    try:
        main()

    except Exception:

        logger.exception(
            "Incremental pipeline failed."
        )

        raise
