
import csv
import logging
import os
import re
import time

from datetime import datetime
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

import psycopg

from dotenv import load_dotenv


# ==================================================
# 1. CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CSV_PATH = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "retail_cleaned.csv"
)

INTEGRATION_DATABASE = "retail_analytics_integration"

EXPECTED_ROWS = 536_641

FETCH_SIZE = 10_000

MAX_REPORTED_ERRORS = 10

LOG_DIR = PROJECT_ROOT / "logs"

LOG_DIR.mkdir(exist_ok=True)

load_dotenv(PROJECT_ROOT / ".env")


# ==================================================
# 2. LOGGING
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_DIR / "integration_verification.log",
            encoding="utf-8",
        ),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger(__name__)


# ==================================================
# 3. INDEPENDENT COLUMN MAPPING
# ==================================================

COLUMN_PAIRS = [
    ("InvoiceNo", "invoice_no"),
    ("StockCode", "stock_code"),
    ("Description", "description"),
    ("Quantity", "quantity"),
    ("InvoiceDate", "invoice_date"),
    ("UnitPrice", "unit_price"),
    ("CustomerID", "customer_id"),
    ("Country", "country"),
    ("IsCancellation", "is_cancellation"),
    (
        "HasMissingCustomerID",
        "has_missing_customer_id",
    ),
    (
        "HasMissingDescription",
        "has_missing_description",
    ),
    (
        "HasNonPositiveQuantity",
        "has_non_positive_quantity",
    ),
    (
        "HasNonPositiveUnitPrice",
        "has_non_positive_unit_price",
    ),
    ("LineAmount", "line_amount"),
]

CSV_COLUMNS = [
    "source_record_id"
] + [
    source for source, target in COLUMN_PAIRS
]

DB_COLUMNS = [
    "source_record_id"
] + [
    target for source, target in COLUMN_PAIRS
]

BOOLEAN_COLUMNS = {
    "IsCancellation",
    "HasMissingCustomerID",
    "HasMissingDescription",
    "HasNonPositiveQuantity",
    "HasNonPositiveUnitPrice",
}

NUMERIC_COLUMNS = {
    "UnitPrice",
    "LineAmount",
}

TEXT_COLUMNS = {
    "InvoiceNo",
    "StockCode",
    "Description",
    "Country",
}


# ==================================================
# 4. READ-ONLY DATABASE CONNECTION
# ==================================================

def get_connection():

    database_name = os.getenv("PIPELINE_DB_NAME")

    if database_name != INTEGRATION_DATABASE:

        raise ValueError(
            "Safety stop: independent integration "
            "verification requires "
            "retail_analytics_integration."
        )

    required = [
        "DB_HOST",
        "DB_USER",
        "DB_PASSWORD",
    ]

    missing = [
        setting
        for setting in required
        if not os.getenv(setting)
    ]

    if missing:

        raise ValueError(
            f"Missing database settings: {missing}"
        )

    conn = psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=database_name,
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        connect_timeout=10,
    )

    if conn.info.dbname != INTEGRATION_DATABASE:

        conn.close()

        raise RuntimeError(
            "Connected database verification failed."
        )

    try:

        conn.read_only = True

        conn.isolation_level = (
            psycopg.IsolationLevel.REPEATABLE_READ
        )

    except Exception:

        conn.close()

        raise

    return conn


# ==================================================
# 5. INDEPENDENT VALUE NORMALIZATION
# ==================================================

def normalize_csv_value(column, value):

    if column in TEXT_COLUMNS:

        return None if value == "" else value

    if column in BOOLEAN_COLUMNS:

        normalized = value.strip().lower()

        if normalized == "true":
            return True

        if normalized == "false":
            return False

        raise ValueError(
            f"Invalid boolean in {column}: {value!r}"
        )

    if column in NUMERIC_COLUMNS:

        number = Decimal(value)

        if not number.is_finite():

            raise ValueError(
                f"Non-finite numeric value in {column}"
            )

        return number

    if column == "Quantity":

        return int(value)

    if column == "CustomerID":

        if value.strip() == "":
            return None

        number = Decimal(value)

        if (
            not number.is_finite()
            or number < 0
            or number != number.to_integral_value()
        ):

            raise ValueError(
                f"Invalid customer ID: {value!r}"
            )

        return int(number)

    if column == "InvoiceDate":

        return datetime.strptime(
            value,
            "%Y-%m-%d %H:%M:%S",
        )

    raise ValueError(
        f"Unsupported CSV column: {column}"
    )


def values_match(column, expected, actual):

    if column in NUMERIC_COLUMNS:

        if actual is None:
            return False

        # Allow only tiny floating-point artifacts
        # originating from the original CSV.
        return (
            abs(expected - actual)
            <= Decimal("0.00000001")
        )

    return expected == actual


# ==================================================
# 6. STREAM SOURCE CSV RECORDS
# ==================================================

def iter_csv_records():

    if not CSV_PATH.is_file():

        raise FileNotFoundError(
            f"Source CSV not found: {CSV_PATH}"
        )

    with CSV_PATH.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        if reader.fieldnames is None:

            raise ValueError(
                "CSV has no header."
            )

        if len(reader.fieldnames) != len(
            set(reader.fieldnames)
        ):

            raise ValueError(
                "CSV contains duplicate headers."
            )

        missing = (
            set(CSV_COLUMNS)
            - set(reader.fieldnames)
        )

        if missing:

            raise ValueError(
                f"CSV missing columns: {sorted(missing)}"
            )

        for row_number, row in enumerate(
            reader,
            start=1,
        ):

            if None in row or any(
                row[column] is None
                for column in CSV_COLUMNS
            ):

                raise ValueError(
                    f"Malformed CSV row: {row_number}"
                )

            source_id = row["source_record_id"]

            expected_id = f"SRC{row_number:06d}"

            if source_id != expected_id:

                raise ValueError(
                    "CSV source ID sequence mismatch: "
                    f"expected {expected_id}, "
                    f"found {source_id!r}"
                )

            values = tuple(
                normalize_csv_value(
                    source_column,
                    row[source_column],
                )
                for source_column, target_column
                in COLUMN_PAIRS
            )

            yield (source_id, *values)


# ==================================================
# 7. STREAM DATABASE RECORDS
# ==================================================

def iter_database_records(cursor):

    previous_id = None

    for row in cursor:

        source_id = row[0]

        if (
            source_id is None
            or not re.fullmatch(
                r"SRC[0-9]{6}",
                source_id,
            )
        ):

            raise ValueError(
                f"Invalid database source ID: "
                f"{source_id!r}"
            )

        if (
            previous_id is not None
            and source_id <= previous_id
        ):

            raise ValueError(
                "Duplicate or unordered database "
                f"source ID: {source_id}"
            )

        previous_id = source_id

        yield row


# ==================================================
# 8. RECONCILIATION ENGINE
# ==================================================

def reconcile(source_records, database_records):

    stats = {
        "source_records": 0,
        "database_records": 0,
        "matched_ids": 0,
        "missing_ids": 0,
        "unexpected_ids": 0,
        "mismatched_records": 0,
        "field_mismatches": 0,
        "field_comparisons": 0,
    }

    reported_errors = 0

    source_iterator = iter(source_records)

    database_iterator = iter(database_records)

    def report_error(message, *args):

        nonlocal reported_errors

        if reported_errors < MAX_REPORTED_ERRORS:

            logger.error(message, *args)

            reported_errors += 1

    source = next(source_iterator, None)

    database = next(database_iterator, None)

    # Merge two ordered streams by source ID.
    while source is not None or database is not None:

        if database is None or (
            source is not None
            and source[0] < database[0]
        ):

            stats["source_records"] += 1
            stats["missing_ids"] += 1

            report_error(
                "Missing database record: %s",
                source[0],
            )

            source = next(
                source_iterator,
                None,
            )

            continue

        if source is None or (
            database[0] < source[0]
        ):

            stats["database_records"] += 1
            stats["unexpected_ids"] += 1

            report_error(
                "Unexpected database record: %s",
                database[0],
            )

            database = next(
                database_iterator,
                None,
            )

            continue

        # Both records have the same source ID.
        stats["source_records"] += 1
        stats["database_records"] += 1
        stats["matched_ids"] += 1

        record_has_mismatch = False

        for index, column_pair in enumerate(
            COLUMN_PAIRS,
            start=1,
        ):

            source_column, target_column = (
                column_pair
            )

            expected = source[index]

            actual = database[index]

            stats["field_comparisons"] += 1

            if not values_match(
                source_column,
                expected,
                actual,
            ):

                stats["field_mismatches"] += 1

                record_has_mismatch = True

                report_error(
                    "Mismatch: source_id=%s, column=%s, "
                    "expected=%r, actual=%r",
                    source[0],
                    target_column,
                    expected,
                    actual,
                )

        if record_has_mismatch:

            stats["mismatched_records"] += 1

        if stats["matched_ids"] % 100_000 == 0:

            logger.info(
                "Progress: %s matched source IDs",
                f"{stats['matched_ids']:,}",
            )

        source = next(source_iterator, None)

        database = next(database_iterator, None)

    return stats


# ==================================================
# 9. MAIN VERIFICATION PIPELINE
# ==================================================

def main():

    started = time.perf_counter()

    logger.info(
        "Independent integration verification started."
    )

    logger.info(
        "Source CSV: %s",
        CSV_PATH,
    )

    with get_connection() as conn:

        with conn.cursor() as cursor:

            cursor.execute("""
                SELECT
                    current_database(),
                    current_setting(
                        'transaction_read_only'
                    ),
                    current_setting(
                        'transaction_isolation'
                    );
            """)

            database, read_only, isolation = (
                cursor.fetchone()
            )

            if (
                database != INTEGRATION_DATABASE
                or read_only != "on"
                or isolation != "repeatable read"
            ):

                raise RuntimeError(
                    "Database safety verification failed."
                )

            logger.info(
                "Database: %s",
                database,
            )

            logger.info(
                "Read-only transaction: %s",
                read_only,
            )

            logger.info(
                "Transaction isolation: %s",
                isolation,
            )

            cursor.execute("""
                SELECT
                    COUNT(*),
                    COUNT(source_record_id),
                    COUNT(DISTINCT source_record_id)
                FROM public.retail_transactions;
            """)

            total, populated, unique_ids = (
                cursor.fetchone()
            )

            if (
                total != populated
                or total != unique_ids
            ):

                raise ValueError(
                    "Database source ID integrity failed."
                )

            logger.info(
                "Database records: %s",
                f"{total:,}",
            )

        # Named cursor fetches database rows in batches.
        with conn.cursor(
            name="integration_reconciliation_cursor"
        ) as cursor:

            cursor.itersize = FETCH_SIZE

            cursor.execute(f"""
                SELECT {", ".join(DB_COLUMNS)}
                FROM public.retail_transactions
                ORDER BY source_record_id COLLATE "C";
            """)

            stats = reconcile(
                iter_csv_records(),
                iter_database_records(cursor),
            )

    elapsed = time.perf_counter() - started

    logger.info(
        "===== RECONCILIATION RESULTS ====="
    )

    for key, value in stats.items():

        logger.info(
            "%s: %s",
            key.replace("_", " ").capitalize(),
            f"{value:,}",
        )

    logger.info(
        "Verification time: %.2f seconds",
        elapsed,
    )

    logger.info(
        "Verification throughput: %.2f records/second",
        stats["matched_ids"] / elapsed
        if elapsed > 0 else 0,
    )

    expected_comparisons = (
        EXPECTED_ROWS * len(COLUMN_PAIRS)
    )

    if (
        stats["source_records"] != EXPECTED_ROWS
        or stats["database_records"] != EXPECTED_ROWS
        or stats["database_records"] != total
        or stats["matched_ids"] != EXPECTED_ROWS
        or stats["missing_ids"] != 0
        or stats["unexpected_ids"] != 0
        or stats["mismatched_records"] != 0
        or stats["field_mismatches"] != 0
        or stats["field_comparisons"]
        != expected_comparisons
    ):

        raise ValueError(
            "Independent reconciliation failed."
        )

    logger.info(
        "INDEPENDENT FULL-DATASET "
        "RECONCILIATION PASSED."
    )


# ==================================================
# 10. ENTRY POINT
# ==================================================

if __name__ == "__main__":

    try:

        main()

    except Exception:

        logger.exception(
            "Integration verification failed."
        )

        raise
