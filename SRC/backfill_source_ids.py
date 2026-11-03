
import os
from pathlib import Path
from decimal import Decimal

import pandas as pd
import psycopg
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = PROJECT_ROOT / "data" / "processed" / "retail_cleaned.csv"

load_dotenv(PROJECT_ROOT / ".env")

DATA_COLUMNS = [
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

COPY_COLUMNS = DATA_COLUMNS + ["source_record_id"]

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
    "source_record_id": "source_record_id",
}


def fingerprint_sql(alias):
    columns = ", ".join(
        f"{alias}.{column}" for column in DATA_COLUMNS
    )
    return f"md5(to_jsonb(ROW({columns}))::text)"


def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"CSV not found: {CSV_PATH}")

    print("Reading cleaned CSV...")
    df = pd.read_csv(CSV_PATH)
    df = df.rename(columns=COLUMN_MAPPING)

    missing = set(COPY_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing CSV columns: {sorted(missing)}")

    df = df[COPY_COLUMNS].copy()

    df["invoice_date"] = pd.to_datetime(
        df["invoice_date"], errors="raise"
    )

    df["customer_id"] = pd.to_numeric(
        df["customer_id"], errors="coerce"
    ).astype("Int64")

    for column in ["unit_price", "line_amount"]:
        df[column] = df[column].map(
            lambda value: Decimal(str(value))
            if pd.notna(value) else None
        )

    if df["source_record_id"].isna().any():
        raise ValueError("Some source_record_id values are missing.")

    if not df["source_record_id"].is_unique:
        raise ValueError("Duplicate source_record_id values found.")

    if df.duplicated(subset=DATA_COLUMNS).any():
        raise ValueError("Exact duplicate source records found.")

    expected_rows = len(df)
    print(f"CSV rows validated: {expected_rows:,}")

    df = df.astype(object).where(pd.notna(df), None)
    records = list(df.itertuples(index=False, name=None))

    connection_settings = {
        "host": os.getenv("DB_HOST"),
        "port": os.getenv("DB_PORT"),
        "dbname": os.getenv("DB_NAME"),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
    }

    if not all(connection_settings.values()):
        raise ValueError("Database settings are missing from .env")

    target_fingerprint = fingerprint_sql("t")
    match_condition = " AND ".join(
        f"t.{column} IS NOT DISTINCT FROM s.{column}"
        for column in DATA_COLUMNS
    )

    with psycopg.connect(**connection_settings) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT COUNT(*), COUNT(source_record_id)
                FROM public.retail_transactions;
            """)

            total_rows, populated_ids = cur.fetchone()

            if total_rows != expected_rows:
                raise ValueError(
                    f"Database has {total_rows:,} rows; "
                    f"CSV has {expected_rows:,}. Stopping."
                )

            if populated_ids != 0:
                raise ValueError(
                    "Some source IDs are already populated. Stopping."
                )

            # Create staging table without the identity column.
            cur.execute("""
                CREATE TEMP TABLE source_id_staging
                ON COMMIT DROP AS
                SELECT
                    invoice_no,
                    stock_code,
                    description,
                    quantity,
                    invoice_date,
                    unit_price,
                    customer_id,
                    country,
                    is_cancellation,
                    has_missing_customer_id,
                    has_missing_description,
                    has_non_positive_quantity,
                    has_non_positive_unit_price,
                    line_amount,
                    source_record_id
                FROM public.retail_transactions
                WITH NO DATA;
            """)

            copy_sql = """
                COPY source_id_staging (
                    invoice_no,
                    stock_code,
                    description,
                    quantity,
                    invoice_date,
                    unit_price,
                    customer_id,
                    country,
                    is_cancellation,
                    has_missing_customer_id,
                    has_missing_description,
                    has_non_positive_quantity,
                    has_non_positive_unit_price,
                    line_amount,
                    source_record_id
                ) FROM STDIN
            """

            print("Loading records into temporary staging table...")

            with cur.copy(copy_sql) as copy:
                for record in records:
                    copy.write_row(record)

            cur.execute("""
                SELECT COUNT(*)
                FROM source_id_staging;
            """)

            staged_rows = cur.fetchone()[0]

            if staged_rows != expected_rows:
                raise ValueError(
                    f"Staging count mismatch: {staged_rows:,}"
                )

            # Calculate fingerprints for staged records.
            cur.execute(f"""
                ALTER TABLE source_id_staging
                ADD COLUMN row_fingerprint TEXT;

                UPDATE source_id_staging AS s
                SET row_fingerprint =
                    {fingerprint_sql("s")};
            """)

            print("Indexing staged fingerprints...")

            cur.execute("""
                CREATE INDEX source_id_staging_fingerprint_idx
                ON source_id_staging (row_fingerprint);
            """)

            # Build a temporary fingerprint table for production records.
            print("Calculating existing database fingerprints...")

            cur.execute(f"""
                CREATE TEMP TABLE target_fingerprints
                ON COMMIT DROP AS
                SELECT
                    t.transaction_id,
                    {target_fingerprint} AS row_fingerprint
                FROM public.retail_transactions AS t;
            """)

            cur.execute("""
                CREATE INDEX target_fingerprints_idx
                ON target_fingerprints (row_fingerprint);

                ANALYZE source_id_staging;
                ANALYZE target_fingerprints;
            """)

            # Match fingerprints, then verify all original columns.
            print("Matching indexed fingerprints and verifying records...")

            cur.execute(f"""
                CREATE TEMP TABLE source_id_matches
                ON COMMIT DROP AS
                SELECT
                    s.source_record_id,
                    t.transaction_id
                FROM source_id_staging AS s
                JOIN target_fingerprints AS tf
                    ON tf.row_fingerprint = s.row_fingerprint
                JOIN public.retail_transactions AS t
                    ON t.transaction_id = tf.transaction_id
                   AND {match_condition};
            """)

            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(DISTINCT source_record_id),
                    COUNT(DISTINCT transaction_id)
                FROM source_id_matches;
            """)

            match_rows, unique_source_ids, unique_transactions = (
                cur.fetchone()
            )

            if not (
                match_rows == expected_rows
                and unique_source_ids == expected_rows
                and unique_transactions == expected_rows
            ):
                raise ValueError(
                    "Matching verification failed. "
                    f"Matches: {match_rows:,}; "
                    f"unique source IDs: {unique_source_ids:,}; "
                    f"unique transactions: {unique_transactions:,}. "
                    "Transaction will roll back."
                )

            # Assign IDs only after every match is verified.
            print("Assigning source IDs to existing records...")

            cur.execute("""
                UPDATE public.retail_transactions AS target
                SET source_record_id = matches.source_record_id
                FROM source_id_matches AS matches
                WHERE target.transaction_id = matches.transaction_id;
            """)

            updated_rows = cur.rowcount

            if updated_rows != expected_rows:
                raise ValueError(
                    f"Expected {expected_rows:,} updates, "
                    f"but got {updated_rows:,}. "
                    "Transaction will roll back."
                )

            # Final verification before transaction commit.
            cur.execute("""
                SELECT
                    COUNT(*),
                    COUNT(source_record_id),
                    COUNT(DISTINCT source_record_id)
                FROM public.retail_transactions;
            """)

            total, populated, unique_ids = cur.fetchone()

            if not (
                total == expected_rows
                and populated == expected_rows
                and unique_ids == expected_rows
            ):
                raise ValueError(
                    "Final verification failed. "
                    "Transaction will roll back."
                )

    print("\nBACKFILL SUCCESSFUL")
    print(f"Total database rows: {total:,}")
    print(f"Rows with source IDs: {populated:,}")
    print(f"Unique source IDs: {unique_ids:,}")
    print("All existing records were matched successfully.")


if __name__ == "__main__":
    main()
