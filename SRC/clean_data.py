
from pathlib import Path

import pandas as pd


# --------------------------------------------------
# 1. DEFINE PROJECT PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "data" / "raw" / "Online Retail.xlsx"

OUTPUT_FILE = (
    PROJECT_ROOT / "data" / "processed" / "retail_cleaned.csv"
)

MANIFEST_FILE = (
    PROJECT_ROOT / "data" / "metadata" / "source_manifest.csv"
)


# --------------------------------------------------
# 2. CHECK REQUIRED FILES
# --------------------------------------------------

if not INPUT_FILE.is_file():
    raise FileNotFoundError(
        f"Raw dataset not found: {INPUT_FILE}"
    )

if not MANIFEST_FILE.is_file():
    raise FileNotFoundError(
        f"Source manifest not found: {MANIFEST_FILE}"
    )


# --------------------------------------------------
# 3. READ RAW DATASET
# --------------------------------------------------

print("Reading raw dataset...")

df = pd.read_excel(INPUT_FILE)

original_row_count = len(df)

print("\nMISSING VALUES AFTER READING")
print(df.isna().sum())

print("\nOriginal row count:", original_row_count)


# --------------------------------------------------
# 4. REMOVE EXACT DUPLICATE ROWS
# --------------------------------------------------

df = df.drop_duplicates().copy()

print(
    "Rows after removing exact duplicates:",
    len(df)
)


# --------------------------------------------------
# 5. READ AND VALIDATE SOURCE MANIFEST
# --------------------------------------------------

print("\nReading source manifest...")

manifest = pd.read_csv(MANIFEST_FILE)

required_manifest_columns = {
    "retained_row_number",
    "source_record_id",
}

missing_manifest_columns = (
    required_manifest_columns - set(manifest.columns)
)

if missing_manifest_columns:
    raise ValueError(
        "Manifest is missing required columns: "
        f"{sorted(missing_manifest_columns)}"
    )

if len(manifest) != len(df):
    raise ValueError(
        f"Manifest row count ({len(manifest):,}) "
        f"does not match deduplicated dataset ({len(df):,})."
    )

if manifest["source_record_id"].isna().any():
    raise ValueError(
        "Manifest contains missing source IDs."
    )

manifest["source_record_id"] = (
    manifest["source_record_id"].astype(str).str.strip()
)

if manifest["source_record_id"].eq("").any():
    raise ValueError(
        "Manifest contains blank source IDs."
    )

if manifest["source_record_id"].duplicated().any():
    raise ValueError(
        "Manifest contains duplicate source IDs."
    )

if manifest["retained_row_number"].isna().any():
    raise ValueError(
        "Manifest contains missing retained row numbers."
    )

expected_row_numbers = list(
    range(1, len(manifest) + 1)
)

if manifest["retained_row_number"].tolist() != expected_row_numbers:
    raise ValueError(
        "Manifest retained row numbers are not "
        "sequential and correctly ordered."
    )


# --------------------------------------------------
# 6. ATTACH PERSISTENT SOURCE IDs
# --------------------------------------------------

df["source_record_id"] = (
    manifest["source_record_id"].values
)

print(
    "Unique source IDs assigned:",
    df["source_record_id"].nunique()
)


# --------------------------------------------------
# 7. STANDARDIZE TEXT COLUMNS
# --------------------------------------------------

df["InvoiceNo"] = (
    df["InvoiceNo"].astype(str).str.strip()
)

df["StockCode"] = (
    df["StockCode"].astype(str).str.strip()
)

df["Description"] = (
    df["Description"].str.strip()
)

df["Description"] = (
    df["Description"].replace("", pd.NA)
)

df["Country"] = (
    df["Country"].str.strip()
)

df["Country"] = (
    df["Country"].replace("", pd.NA)
)


# --------------------------------------------------
# 8. CONVERT CUSTOMER ID
# --------------------------------------------------

df["CustomerID"] = pd.to_numeric(
    df["CustomerID"],
    errors="coerce"
).astype("Int64")


# --------------------------------------------------
# 9. CREATE DATA-QUALITY FLAGS
# --------------------------------------------------

df["IsCancellation"] = (
    df["InvoiceNo"].str.startswith("C")
)

df["HasMissingCustomerID"] = (
    df["CustomerID"].isna()
)

df["HasMissingDescription"] = (
    df["Description"].isna()
)

df["HasNonPositiveQuantity"] = (
    df["Quantity"] <= 0
)

df["HasNonPositiveUnitPrice"] = (
    df["UnitPrice"] <= 0
)


# --------------------------------------------------
# 10. CALCULATE LINE AMOUNT
# --------------------------------------------------

df["LineAmount"] = (
    df["Quantity"] * df["UnitPrice"]
)


# --------------------------------------------------
# 11. SAVE PROCESSED DATASET
# --------------------------------------------------

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

df.to_csv(
    OUTPUT_FILE,
    index=False
)

print("\nProcessed dataset saved successfully.")


# --------------------------------------------------
# 12. READ AND VALIDATE SAVED DATASET
# --------------------------------------------------

saved_df = pd.read_csv(OUTPUT_FILE)

expected_columns = [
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
]

if saved_df.columns.tolist() != expected_columns:
    raise ValueError(
        "Output columns do not match expected schema."
    )

if len(saved_df) != len(df):
    raise ValueError(
        "Output row count validation failed."
    )

if saved_df["source_record_id"].isna().any():
    raise ValueError(
        "Output contains missing source IDs."
    )

if saved_df["source_record_id"].duplicated().any():
    raise ValueError(
        "Output contains duplicate source IDs."
    )

if (
    saved_df["source_record_id"].tolist()
    != df["source_record_id"].tolist()
):
    raise ValueError(
        "Output source IDs do not match original order."
    )

if saved_df["source_record_id"].nunique() != len(saved_df):
    raise ValueError(
        "Output source ID uniqueness validation failed."
    )


# --------------------------------------------------
# 13. DISPLAY TRANSFORMATION SUMMARY
# --------------------------------------------------

print("\n" + "=" * 45)
print("TRANSFORMATION SUMMARY")
print("=" * 45)

print("Original rows:", original_row_count)

print("Rows after duplicate removal:", len(df))

print("Rows saved:", len(saved_df))

print("Columns saved:", len(saved_df.columns))

print(
    "Unique source IDs:",
    saved_df["source_record_id"].nunique()
)

print(
    "Cancellation rows:",
    saved_df["IsCancellation"].sum()
)

print(
    "Missing customer IDs:",
    saved_df["HasMissingCustomerID"].sum()
)

print(
    "Missing descriptions:",
    saved_df["HasMissingDescription"].sum()
)

print(
    "Non-positive quantities:",
    saved_df["HasNonPositiveQuantity"].sum()
)

print(
    "Non-positive unit prices:",
    saved_df["HasNonPositiveUnitPrice"].sum()
)

print("\nOutput file:", OUTPUT_FILE)

print("\nAll validations passed!")
