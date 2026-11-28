
import hashlib
import json
import os
import time

from pathlib import Path

import psycopg

from dotenv import load_dotenv


# ==================================================
# 1. CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

INTEGRATION_DATABASE = "retail_analytics_integration"

FETCH_SIZE = 10_000


# ==================================================
# 2. READ-ONLY DATABASE CONNECTION
# ==================================================

def get_connection():

    database_name = os.getenv("PIPELINE_DB_NAME")

    if database_name != INTEGRATION_DATABASE:

        raise ValueError(
            "Safety stop: only the integration "
            "database is permitted."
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
# 3. GENERATE DATABASE FINGERPRINT
# ==================================================

def generate_fingerprint():

    started = time.perf_counter()

    digest = hashlib.sha256()

    total_records = 0

    with get_connection() as conn:

        with conn.cursor() as cur:

            cur.execute("""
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
                cur.fetchone()
            )

            if (
                database != INTEGRATION_DATABASE
                or read_only != "on"
                or isolation != "repeatable read"
            ):

                raise RuntimeError(
                    "Database safety validation failed."
                )

        with conn.cursor(
            name="fingerprint_cursor"
        ) as cur:

            cur.itersize = FETCH_SIZE

            cur.execute("""
                SELECT
                    transaction_id,
                    source_record_id,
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
                    line_amount
                FROM public.retail_transactions
                ORDER BY source_record_id COLLATE "C";
            """)

            for row in cur:

                serialized = json.dumps(
                    row,
                    default=str,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )

                digest.update(
                    serialized.encode("utf-8")
                )

                digest.update(b"\n")

                total_records += 1

    elapsed = time.perf_counter() - started

    return {
        "database": database,
        "records": total_records,
        "columns": 16,
        "sha256": digest.hexdigest(),
        "read_only": read_only,
        "elapsed_seconds": round(elapsed, 2),
    }


# ==================================================
# 4. SCRIPT ENTRY POINT
# ==================================================

if __name__ == "__main__":

    result = generate_fingerprint()

    print(
        json.dumps(
            result,
            indent=4,
        )
    )
