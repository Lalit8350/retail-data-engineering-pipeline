
import csv

from decimal import Decimal
from pathlib import Path


# ==================================================
# 1. CONFIGURATION
# ==================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

SOURCE_CSV = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "retail_cleaned.csv"
)

OUTPUT_CSV = (
    PROJECT_ROOT
    / "data"
    / "test"
    / "retail_integration_batch.csv"
)

EXPECTED_SOURCE_ROWS = 536_641

REQUIRED_COLUMNS = {
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
    "source_record_id",
    "IsCancellation",
    "HasMissingCustomerID",
    "HasMissingDescription",
    "HasNonPositiveQuantity",
    "HasNonPositiveUnitPrice",
    "LineAmount",
}


# ==================================================
# 2. READ ORIGINAL SOURCE RECORDS
# ==================================================

def read_source_records():

    if not SOURCE_CSV.is_file():

        raise FileNotFoundError(
            f"Source CSV not found: {SOURCE_CSV}"
        )

    selected = {}

    total_records = 0

    required_ids = {
        "SRC000001",
        "SRC000002",
        "SRC000003",
    }

    with SOURCE_CSV.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        fieldnames = reader.fieldnames

        if fieldnames is None:

            raise ValueError(
                "Source CSV has no header."
            )

        if (
            len(fieldnames) != 15
            or set(fieldnames) != REQUIRED_COLUMNS
        ):

            raise ValueError(
                "Unexpected source CSV schema."
            )

        for row in reader:

            total_records += 1

            source_id = row["source_record_id"]

            expected_id = (
                f"SRC{total_records:06d}"
            )

            if source_id != expected_id:

                raise ValueError(
                    "Unexpected source ID sequence: "
                    f"{source_id}"
                )

            if source_id in required_ids:

                selected[source_id] = row.copy()

    if total_records != EXPECTED_SOURCE_ROWS:

        raise ValueError(
            f"Unexpected source count: {total_records}"
        )

    if set(selected) != required_ids:

        raise ValueError(
            "Required source records were not found."
        )

    return fieldnames, selected


# ==================================================
# 3. UPDATE DERIVED BUSINESS VALUES
# ==================================================

def set_quantity(row, quantity):

    if quantity <= 0:

        raise ValueError(
            "Fixture quantity must be positive."
        )

    unit_price = Decimal(row["UnitPrice"])

    row["Quantity"] = str(quantity)

    row["LineAmount"] = str(
        (Decimal(quantity) * unit_price).quantize(
            Decimal("0.0001")
        )
    )

    row["HasNonPositiveQuantity"] = "False"

    return row


# ==================================================
# 4. CREATE SYNTHETIC NEW RECORD
# ==================================================

def create_new_record(
    source_id,
    invoice_no,
    stock_code,
    description,
    quantity,
    unit_price,
    customer_id,
):

    return {
        "InvoiceNo": invoice_no,
        "StockCode": stock_code,
        "Description": description,
        "Quantity": str(quantity),
        "InvoiceDate": "2011-12-10 10:00:00",
        "UnitPrice": str(unit_price),
        "CustomerID": str(customer_id),
        "Country": "United Kingdom",
        "source_record_id": source_id,
        "IsCancellation": "False",
        "HasMissingCustomerID": "False",
        "HasMissingDescription": "False",
        "HasNonPositiveQuantity": "False",
        "HasNonPositiveUnitPrice": "False",
        "LineAmount": str(
            (
                Decimal(quantity)
                * Decimal(unit_price)
            ).quantize(Decimal("0.0001"))
        ),
    }


# ==================================================
# 5. BUILD MIXED INCREMENTAL BATCH
# ==================================================

def build_batch(selected):

    updated_first = set_quantity(
        selected["SRC000001"].copy(),
        10,
    )

    updated_second = set_quantity(
        selected["SRC000002"].copy(),
        12,
    )

    unchanged = selected["SRC000003"].copy()

    inserted_first = create_new_record(
        source_id="SRC536642",
        invoice_no="990001",
        stock_code="INT001",
        description="Integration Test Product A",
        quantity=5,
        unit_price="20.0000",
        customer_id=99991,
    )

    inserted_second = create_new_record(
        source_id="SRC536643",
        invoice_no="990002",
        stock_code="INT002",
        description="Integration Test Product B",
        quantity=3,
        unit_price="15.0000",
        customer_id=99992,
    )

    return [
        updated_first,
        updated_second,
        unchanged,
        inserted_first,
        inserted_second,
    ]


# ==================================================
# 6. VALIDATE GENERATED BATCH
# ==================================================

def validate_batch(batch, selected):

    expected_ids = [
        "SRC000001",
        "SRC000002",
        "SRC000003",
        "SRC536642",
        "SRC536643",
    ]

    actual_ids = [
        row["source_record_id"]
        for row in batch
    ]

    if actual_ids != expected_ids:

        raise ValueError(
            "Unexpected integration batch IDs."
        )

    if len(set(actual_ids)) != 5:

        raise ValueError(
            "Duplicate source IDs in batch."
        )

    if batch[0] == selected["SRC000001"]:

        raise ValueError(
            "First update contains no changes."
        )

    if batch[1] == selected["SRC000002"]:

        raise ValueError(
            "Second update contains no changes."
        )

    if batch[2] != selected["SRC000003"]:

        raise ValueError(
            "Unchanged record was modified."
        )

    for row in batch:

        if set(row) != REQUIRED_COLUMNS:

            raise ValueError(
                "Unexpected batch record schema."
            )

        expected_amount = (
            Decimal(row["Quantity"])
            * Decimal(row["UnitPrice"])
        )

        actual_amount = Decimal(
            row["LineAmount"]
        )

        if abs(
            expected_amount - actual_amount
        ) > Decimal("0.00000001"):

            raise ValueError(
                "Incorrect line amount for "
                f"{row['source_record_id']}"
            )


# ==================================================
# 7. WRITE INTEGRATION FIXTURE
# ==================================================

def write_batch(fieldnames, batch):

    if SOURCE_CSV.resolve() == OUTPUT_CSV.resolve():

        raise RuntimeError(
            "Safety stop: output cannot overwrite "
            "the original source CSV."
        )

    OUTPUT_CSV.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_CSV.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )

        writer.writeheader()

        writer.writerows(batch)


# ==================================================
# 8. MAIN
# ==================================================

def main():

    fieldnames, selected = read_source_records()

    batch = build_batch(selected)

    validate_batch(batch, selected)

    write_batch(fieldnames, batch)

    print("===== INTEGRATION BATCH CREATED =====")

    print(f"Output: {OUTPUT_CSV}")
    print(f"Total records: {len(batch)}")
    print("Expected inserts: 2")
    print("Expected updates: 2")
    print("Expected skips: 1")

    print("\n===== BATCH CONTENTS =====")

    for row in batch:

        print(
            row["source_record_id"],
            row["Quantity"],
            row["UnitPrice"],
            row["LineAmount"],
            sep=" | ",
        )

    print("\nOriginal source CSV: unchanged")
    print("Database writes: None")

    print(
        "INTEGRATION BATCH GENERATION PASSED."
    )


if __name__ == "__main__":

    main()
