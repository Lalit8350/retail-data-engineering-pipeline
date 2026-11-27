
import logging
import os
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv


# --------------------------------------------------
# 1. PROJECT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = PROJECT_ROOT / "logs"

LOG_DIR.mkdir(parents=True, exist_ok=True)

LOG_FILE = LOG_DIR / "verification.log"

TEST_DATABASE = "retail_analytics_test"

TEST_CSV = (
    PROJECT_ROOT / "data" / "test" / "retail_test.csv"
)

load_dotenv(PROJECT_ROOT / ".env")


# --------------------------------------------------
# 2. LOGGING CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger("pipeline_verification")


# --------------------------------------------------
# 3. COLUMN CONFIGURATION
# --------------------------------------------------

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

BUSINESS_COLUMNS = list(COLUMN_MAPPING.values())

ALL_COLUMNS = ["source_record_id"] + BUSINESS_COLUMNS

BOOLEAN_COLUMNS = {
    "is_cancellation",
    "has_missing_customer_id",
    "has_missing_description",
    "has_non_positive_quantity",
    "has_non_positive_unit_price",
}

INTEGER_COLUMNS = {
    "quantity",
    "customer_id",
}

DECIMAL_COLUMNS = {
    "unit_price",
    "line_amount",
}


# --------------------------------------------------
# 4. READ-ONLY DATABASE CONNECTION
# --------------------------------------------------

def get_connection():

    database_name = os.getenv("PIPELINE_DB_NAME")

    if database_name != TEST_DATABASE:
        raise ValueError(
            "Safety stop: verification is restricted to "
            "retail_analytics_test."
        )

    required = ["DB_HOST", "DB_USER", "DB_PASSWORD"]

    missing = [
        name for name in required
        if not os.getenv(name)
    ]

    if missing:
        raise ValueError(
            f"Missing database settings: {', '.join(missing)}"
        )

    conn = psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=TEST_DATABASE,
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=10,
    )

    if conn.info.dbname != TEST_DATABASE:
        conn.close()

        raise RuntimeError(
            "Connected database verification failed."
        )

    conn.read_only = True

    return conn


# --------------------------------------------------
# 5. NORMALIZE VALUES FOR COMPARISON
# --------------------------------------------------

def normalize_value(column, value):

    if pd.isna(value):
        return None

    if column in DECIMAL_COLUMNS:
        return Decimal(str(value))

    if column in INTEGER_COLUMNS:
        number = Decimal(str(value))

        if number != number.to_integral_value():
            raise ValueError(
                f"Invalid integer value in {column}: {value}"
            )

        return int(number)

    if column in BOOLEAN_COLUMNS:

        normalized = str(value).strip().lower()

        if normalized in {"true", "1", "t"}:
            return True

        if normalized in {"false", "0", "f"}:
            return False

        raise ValueError(
            f"Invalid boolean value in {column}: {value}"
        )

    if column == "invoice_date":
        return pd.Timestamp(value).to_pydatetime()

    return str(value)


def normalize_record(record):

    return tuple(
        normalize_value(column, value)
        for column, value in zip(ALL_COLUMNS, record)
    )


# --------------------------------------------------
# 6. READ AND VALIDATE SOURCE CSV
# --------------------------------------------------

def read_expected_records():

    csv_path = Path(
        os.getenv("CSV_PATH", str(TEST_CSV))
    ).resolve()

    if csv_path != TEST_CSV.resolve():
        raise ValueError(
            "Safety stop: only the synthetic test CSV "
            "is permitted."
        )

    if not csv_path.is_file():
        raise FileNotFoundError(
            f"Synthetic test CSV not found: {csv_path}"
        )

    logger.info("Reading source CSV: %s", csv_path)

    df = pd.read_csv(csv_path, dtype=str)

    df = df.rename(columns=COLUMN_MAPPING)

    missing = set(ALL_COLUMNS) - set(df.columns)

    if missing:
        raise ValueError(
            f"CSV missing columns: {sorted(missing)}"
        )

    df = df[ALL_COLUMNS].copy()

    if df.empty:
        raise ValueError("Synthetic CSV is empty.")

    if df["source_record_id"].isna().any():
        raise ValueError("CSV contains missing source IDs.")

    df["source_record_id"] = (
        df["source_record_id"].str.strip()
    )

    if (df["source_record_id"] == "").any():
        raise ValueError("CSV contains blank source IDs.")

    if df["source_record_id"].duplicated().any():
        raise ValueError("CSV contains duplicate source IDs.")

    expected_records = {}

    for record in df.itertuples(index=False, name=None):

        normalized = normalize_record(record)

        source_id = normalized[0]

        expected_records[source_id] = normalized

    return expected_records


# --------------------------------------------------
# 7. READ AND VALIDATE DATABASE RECORDS
# --------------------------------------------------

def read_actual_records():

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("SHOW transaction_read_only;")

            read_only_status = cur.fetchone()[0]

            if read_only_status != "on":
                raise RuntimeError(
                    "Database transaction is not read-only."
                )

            logger.info(
                "Read-only database transaction confirmed."
            )

            cur.execute(
                f"""
                SELECT {", ".join(ALL_COLUMNS)}
                FROM public.retail_transactions;
                """
            )

            rows = cur.fetchall()

    actual_records = {}

    for record in rows:

        normalized = normalize_record(record)

        source_id = normalized[0]

        if source_id is None or not source_id.strip():
            raise ValueError(
                "Database contains missing or blank source IDs."
            )

        if source_id in actual_records:
            raise ValueError(
                f"Duplicate database source ID: {source_id}"
            )

        actual_records[source_id] = normalized

    return actual_records


# --------------------------------------------------
# 8. SOURCE-TO-TARGET RECONCILIATION
# --------------------------------------------------

def main():

    logger.info("=" * 60)
    logger.info("INDEPENDENT DATABASE VERIFICATION STARTED")
    logger.info("Target database: %s", TEST_DATABASE)

    expected_records = read_expected_records()
    actual_records = read_actual_records()

    expected_count = len(expected_records)
    actual_count = len(actual_records)

    logger.info("Expected records: %s", expected_count)
    logger.info("Actual records: %s", actual_count)

    expected_ids = set(expected_records)
    actual_ids = set(actual_records)

    missing_ids = expected_ids - actual_ids
    unexpected_ids = actual_ids - expected_ids

    logger.info("Missing source IDs: %s", len(missing_ids))
    logger.info("Unexpected source IDs: %s", len(unexpected_ids))

    mismatches = []

    for source_id in sorted(expected_ids & actual_ids):

        expected = expected_records[source_id]
        actual = actual_records[source_id]

        for index, column in enumerate(ALL_COLUMNS):

            if expected[index] != actual[index]:

                mismatches.append(
                    (
                        source_id,
                        column,
                        expected[index],
                        actual[index],
                    )
                )

    logger.info("Column value mismatches: %s", len(mismatches))

    for mismatch in mismatches[:10]:

        source_id, column, expected, actual = mismatch

        logger.error(
            "Mismatch | ID=%s | Column=%s | "
            "Expected=%r | Actual=%r",
            source_id,
            column,
            expected,
            actual,
        )

    if (
        expected_count != actual_count
        or missing_ids
        or unexpected_ids
        or mismatches
    ):
        raise ValueError(
            "Source-to-target reconciliation failed."
        )

    logger.info("All source IDs verified.")
    logger.info("All 14 business columns verified.")
    logger.info("Status: SUCCESS")
    logger.info("INDEPENDENT DATABASE VERIFICATION PASSED")
    logger.info("=" * 60)


# --------------------------------------------------
# 9. SCRIPT ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":

    try:
        main()

    except Exception:
        logger.exception(
            "INDEPENDENT DATABASE VERIFICATION FAILED"
        )
        raise
