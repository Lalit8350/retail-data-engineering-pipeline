
import pandas as pd
import pytest

pytestmark = pytest.mark.dataset
import numpy as np

from pathlib import Path


# --------------------------------------------------
# 1. PROJECT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "retail_cleaned.csv"
)

MANIFEST_FILE = (
    PROJECT_ROOT
    / "data"
    / "metadata"
    / "source_manifest.csv"
)

EXPECTED_ROW_COUNT = 536641

EXPECTED_COLUMNS = [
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

BUSINESS_COLUMNS = [
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
]


# --------------------------------------------------
# 2. PYTEST FIXTURES
# --------------------------------------------------

@pytest.fixture(scope="module")
def cleaned_data():

    assert OUTPUT_FILE.exists(), (
        f"Processed CSV not found: {OUTPUT_FILE}"
    )

    return pd.read_csv(
        OUTPUT_FILE,
        dtype={
            "source_record_id": "string",
            "InvoiceNo": "string",
        },
    )


@pytest.fixture(scope="module")
def source_manifest():

    assert MANIFEST_FILE.exists(), (
        f"Source manifest not found: {MANIFEST_FILE}"
    )

    return pd.read_csv(
        MANIFEST_FILE,
        dtype={"source_record_id": "string"},
    )


# --------------------------------------------------
# 3. FILE AND SCHEMA VALIDATION
# --------------------------------------------------

def test_output_file_exists():

    assert OUTPUT_FILE.is_file()


def test_output_file_not_empty():

    assert OUTPUT_FILE.stat().st_size > 0


def test_exact_row_count(cleaned_data):

    assert len(cleaned_data) == EXPECTED_ROW_COUNT


def test_exact_column_count(cleaned_data):

    assert len(cleaned_data.columns) == 15


def test_exact_column_order(cleaned_data):

    assert cleaned_data.columns.tolist() == EXPECTED_COLUMNS


# --------------------------------------------------
# 4. DUPLICATE VALIDATION
# --------------------------------------------------

def test_no_exact_duplicate_rows(cleaned_data):

    assert not cleaned_data.duplicated().any()


def test_no_duplicate_business_records(cleaned_data):

    assert not cleaned_data.duplicated(
        subset=BUSINESS_COLUMNS
    ).any(), (
        "Duplicate business records detected"
    )


# --------------------------------------------------
# 5. SOURCE RECORD ID VALIDATION
# --------------------------------------------------

def test_source_ids_not_missing(cleaned_data):

    assert cleaned_data["source_record_id"].notna().all()


def test_source_ids_not_blank(cleaned_data):

    assert (
        cleaned_data["source_record_id"]
        .str.strip()
        .ne("")
        .all()
    )


def test_source_ids_unique(cleaned_data):

    assert cleaned_data["source_record_id"].is_unique


def test_source_id_format(cleaned_data):

    assert (
        cleaned_data["source_record_id"]
        .str.fullmatch(r"SRC[0-9]{6}")
        .fillna(False)
        .all()
    )


# --------------------------------------------------
# 6. MANIFEST VALIDATION
# --------------------------------------------------

def test_manifest_row_count(source_manifest):

    assert len(source_manifest) == EXPECTED_ROW_COUNT


def test_manifest_columns(source_manifest):

    assert source_manifest.columns.tolist() == [
        "retained_row_number",
        "source_record_id",
    ]


def test_manifest_source_ids_unique(source_manifest):

    assert source_manifest["source_record_id"].is_unique


def test_manifest_row_number_sequence(source_manifest):

    expected = np.arange(
        1,
        EXPECTED_ROW_COUNT + 1,
    )

    actual = source_manifest[
        "retained_row_number"
    ].to_numpy()

    np.testing.assert_array_equal(
        actual,
        expected,
    )


def test_source_ids_match_manifest(
    cleaned_data,
    source_manifest,
):

    pd.testing.assert_series_equal(
        cleaned_data["source_record_id"],
        source_manifest["source_record_id"],
        check_names=False,
    )


# --------------------------------------------------
# 7. BUSINESS CALCULATION VALIDATION
# --------------------------------------------------

def test_line_amount_calculation(cleaned_data):

    expected = (
        cleaned_data["Quantity"]
        * cleaned_data["UnitPrice"]
    )

    np.testing.assert_allclose(
        cleaned_data["LineAmount"],
        expected,
        rtol=0,
        atol=0.000001,
        equal_nan=False,
    )


# --------------------------------------------------
# 8. DATA QUALITY FLAG VALIDATION
# --------------------------------------------------

def test_cancellation_flag(cleaned_data):

    expected = (
        cleaned_data["InvoiceNo"]
        .str.startswith("C", na=False)
    )

    np.testing.assert_array_equal(
        cleaned_data["IsCancellation"].to_numpy(),
        expected.to_numpy(),
    )


def test_missing_customer_id_flag(cleaned_data):

    expected = cleaned_data["CustomerID"].isna()

    np.testing.assert_array_equal(
        cleaned_data["HasMissingCustomerID"],
        expected,
    )


def test_missing_description_flag(cleaned_data):

    expected = (
        cleaned_data["Description"].isna()
        | cleaned_data["Description"]
        .fillna("")
        .str.strip()
        .eq("")
    )

    np.testing.assert_array_equal(
        cleaned_data["HasMissingDescription"],
        expected,
    )


def test_non_positive_quantity_flag(cleaned_data):

    expected = cleaned_data["Quantity"] <= 0

    np.testing.assert_array_equal(
        cleaned_data["HasNonPositiveQuantity"],
        expected,
    )


def test_non_positive_unit_price_flag(cleaned_data):

    expected = cleaned_data["UnitPrice"] <= 0

    np.testing.assert_array_equal(
        cleaned_data["HasNonPositiveUnitPrice"],
        expected,
    )


# --------------------------------------------------
# 9. DATASET BASELINE VALIDATION
# --------------------------------------------------

@pytest.mark.parametrize(
    "column, expected_count",
    [
        ("IsCancellation", 9251),
        ("HasMissingCustomerID", 135037),
        ("HasMissingDescription", 1455),
        ("HasNonPositiveQuantity", 10587),
        ("HasNonPositiveUnitPrice", 2512),
    ],
)
def test_expected_quality_flag_counts(
    cleaned_data,
    column,
    expected_count,
):

    actual_count = int(cleaned_data[column].sum())

    assert actual_count == expected_count, (
        f"{column}: expected {expected_count}, "
        f"found {actual_count}"
    )
