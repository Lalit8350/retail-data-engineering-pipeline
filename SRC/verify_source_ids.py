
import numpy as np
import os
import sys
from decimal import Decimal
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
CSV_PATH = BASE_DIR / "data" / "processed" / "retail_cleaned.csv"

load_dotenv(BASE_DIR / ".env")


def connect_db():
    return psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
    )


def normalize(value):
    """Normalize CSV and PostgreSQL values for reliable comparison."""

    if pd.isna(value):
        return None

    # Handle Python and NumPy Boolean values
    if isinstance(value, (bool, np.bool_)):
        return bool(value)

    # Normalize numeric values to PostgreSQL's four-decimal precision
    if isinstance(value, (int, float, np.integer, np.floating, Decimal)):
        return Decimal(str(value)).quantize(Decimal("0.0001"))

    # Normalize text and datetime values
    return str(value).strip()

def main():
    print("Reading cleaned CSV...")

    df = pd.read_csv(CSV_PATH)

    if df["source_record_id"].isna().any():
        raise ValueError("CSV contains missing source IDs.")

    if df["source_record_id"].duplicated().any():
        raise ValueError("CSV contains duplicate source IDs.")

    print(f"CSV records: {len(df):,}")
    print("Connecting to PostgreSQL...")

    columns = [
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

    csv_columns = [
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
    "IsCancellation",
    "HasMissingCustomerID",
    "HasMissingDescription",
    "HasNonPositiveQuantity",
    "HasNonPositiveUnitPrice",
    "LineAmount",
]

    mismatch_count = 0
    checked_count = 0
    examples = []

    with connect_db() as conn:
        with conn.cursor(name="source_id_verification") as cur:

            cur.execute("""
                SELECT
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
                ORDER BY source_record_id
            """)

            csv_records = df.set_index("source_record_id")

            for db_row in cur:
                source_id = db_row[0]

                if source_id not in csv_records.index:
                    mismatch_count += 1
                    if len(examples) < 10:
                        examples.append(
                            f"{source_id}: ID not found in CSV"
                        )
                    continue

                csv_row = csv_records.loc[source_id]

                for index, (db_column, csv_column) in enumerate(
                    zip(columns, csv_columns), start=1
                ):
                    db_value = normalize(db_row[index])
                    csv_value = normalize(csv_row[csv_column])

                    if db_value != csv_value:
                        mismatch_count += 1

                        if len(examples) < 10:
                            examples.append(
                                f"{source_id}, {db_column}: "
                                f"CSV={csv_value}, DB={db_value}"
                            )

                checked_count += 1

    print("\n========== VERIFICATION RESULTS ==========")
    print(f"CSV records: {len(df):,}")
    print(f"Database records checked: {checked_count:,}")
    print(f"Total mismatches: {mismatch_count:,}")

    if examples:
        print("\nFirst mismatch examples:")
        for example in examples:
            print(example)

    if checked_count != len(df) or mismatch_count:
        print("\nVERIFICATION FAILED.")
        sys.exit(1)

    print("\nVERIFICATION PASSED.")
    print("All source IDs and business columns match.")


if __name__ == "__main__":
    main()
