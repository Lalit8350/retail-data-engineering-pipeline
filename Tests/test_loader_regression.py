
from decimal import Decimal
from unittest.mock import MagicMock

import pandas as pd
import pytest

from SRC import load_data as loader


# ==================================================
# 1. DATABASE CONNECTION PROTECTION
# ==================================================

@pytest.fixture(autouse=True)
def block_database_connections(monkeypatch):

    connection = MagicMock(
        side_effect=AssertionError(
            "Real database connections are prohibited."
        )
    )

    monkeypatch.setattr(
        loader.psycopg,
        "connect",
        connection,
    )

    yield connection

    connection.assert_not_called()


# ==================================================
# 2. TEMPORARY CSV FIXTURE
# ==================================================

@pytest.fixture
def valid_dataframe():

    return pd.DataFrame([
        {
            "InvoiceNo": "536365",
            "StockCode": "85123A",
            "Description": "Test product",
            "Quantity": "6",
            "InvoiceDate": "2010-12-01 08:26:00",
            "UnitPrice": "2.5500",
            "CustomerID": "17850",
            "Country": "United Kingdom",
            "source_record_id": "SRC000001",
            "IsCancellation": "False",
            "HasMissingCustomerID": "False",
            "HasMissingDescription": "False",
            "HasNonPositiveQuantity": "False",
            "HasNonPositiveUnitPrice": "False",
            "LineAmount": "15.3000",
        }
    ])


@pytest.fixture
def temporary_csv(tmp_path):

    return tmp_path / "retail_regression.csv"


# ==================================================
# 3. DATABASE SAFETY
# ==================================================

@pytest.mark.parametrize(
    "database",
    [
        "retail_analytics",
        "postgres",
        "unknown_database",
        "",
        None,
    ],
)
def test_unauthorized_path_database(
    database,
    temporary_csv,
):

    with pytest.raises(
        ValueError,
        match="Safety stop",
    ):

        loader.validate_input_path(
            database,
            temporary_csv,
        )


@pytest.mark.parametrize(
    "database",
    [
        "retail_analytics",
        "postgres",
        "unknown_database",
    ],
)
def test_unauthorized_preparation_database(
    database,
    valid_dataframe,
    temporary_csv,
):

    valid_dataframe.to_csv(
        temporary_csv,
        index=False,
    )

    with pytest.raises(
        ValueError,
        match="Safety stop",
    ):

        loader.prepare_dataframe(
            temporary_csv,
            database,
        )


# ==================================================
# 4. QUANTITY VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("0", 0),
        ("1", 1),
        ("-1", -1),
        ("+10", 10),
        (" 25 ", 25),
        ("2147483647", 2147483647),
        ("-2147483648", -2147483648),
    ],
)
def test_valid_quantity(value, expected):

    assert loader.parse_quantity(value) == expected


@pytest.mark.parametrize(
    "value",
    [
        "",
        "abc",
        "1.5",
        "1.0",
        "NaN",
        "Infinity",
        "1e3",
        "1,000",
        None,
    ],
)
def test_invalid_quantity_format(value):

    with pytest.raises(
        ValueError,
        match="Invalid quantity",
    ):

        loader.parse_quantity(value)


@pytest.mark.parametrize(
    "value",
    [
        "2147483648",
        "-2147483649",
        "999999999999999999",
    ],
)
def test_quantity_overflow(value):

    with pytest.raises(
        ValueError,
        match="INTEGER range",
    ):

        loader.parse_quantity(value)


# ==================================================
# 5. DECIMAL VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "value, precision, expected",
    [
        ("0", 12, "0.0000"),
        ("2.55", 12, "2.5500"),
        ("-15.30", 18, "-15.3000"),
        (" 10.25 ", 12, "10.2500"),
        ("99999999.9999", 12, "99999999.9999"),
        ("-99999999.9999", 12, "-99999999.9999"),
        ("99999999999999.9999", 18,
         "99999999999999.9999"),
        ("2.550000000000001", 12, "2.5500"),
        ("2.55000001", 12, "2.5500"),
    ],
)
def test_valid_decimal(
    value,
    precision,
    expected,
):

    assert loader.parse_decimal(
        value,
        precision,
    ) == Decimal(expected)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "invalid",
        "abc",
        "1,000.00",
        None,
    ],
)
def test_invalid_decimal_format(value):

    with pytest.raises(
        ValueError,
        match="Invalid decimal value",
    ):

        loader.parse_decimal(value, 12)


@pytest.mark.parametrize(
    "value",
    [
        "NaN",
        "sNaN",
        "Infinity",
        "-Infinity",
    ],
)
def test_non_finite_decimal(value):

    with pytest.raises(
        ValueError,
        match="Non-finite decimal value",
    ):

        loader.parse_decimal(value, 12)


@pytest.mark.parametrize(
    "value, precision",
    [
        ("100000000", 12),
        ("-100000000", 12),
        ("100000000000000", 18),
        ("-100000000000000", 18),
    ],
)
def test_decimal_overflow(value, precision):

    with pytest.raises(
        ValueError,
        match="range",
    ):

        loader.parse_decimal(value, precision)


@pytest.mark.parametrize(
    "value",
    [
        "2.55001",
        "2.55000002",
        "-2.55000002",
        "0.00005",
    ],
)
def test_excessive_decimal_precision(value):

    with pytest.raises(
        ValueError,
        match="Unexpected decimal precision",
    ):

        loader.parse_decimal(value, 12)


# ==================================================
# 6. DUPLICATE MAPPED COLUMN VALIDATION
# ==================================================

def test_duplicate_mapped_columns(
    valid_dataframe,
    temporary_csv,
):

    # InvoiceNo is renamed to invoice_no.
    # Providing both creates a duplicate mapped name.

    valid_dataframe["invoice_no"] = "536365"

    valid_dataframe.to_csv(
        temporary_csv,
        index=False,
    )

    with pytest.raises(
        ValueError,
        match="duplicate column names",
    ):

        loader.prepare_dataframe(
            temporary_csv,
            loader.INTEGRATION_DATABASE,
        )


# ==================================================
# 7. FULL DATASET SOURCE ID VALIDATION
# ==================================================

def test_valid_full_dataset_id_range(
    valid_dataframe,
    temporary_csv,
    monkeypatch,
):

    second = valid_dataframe.copy(deep=True)

    second.loc[0, "source_record_id"] = "SRC000002"

    records = pd.concat(
        [valid_dataframe, second],
        ignore_index=True,
    )

    records.to_csv(
        temporary_csv,
        index=False,
    )

    monkeypatch.setattr(
        loader,
        "FULL_CSV",
        temporary_csv,
    )

    monkeypatch.setattr(
        loader,
        "EXPECTED_FULL_ROWS",
        2,
    )

    result = loader.prepare_dataframe(
        temporary_csv,
        loader.INTEGRATION_DATABASE,
    )

    assert len(result) == 2

    assert set(result["source_record_id"]) == {
        "SRC000001",
        "SRC000002",
    }


def test_invalid_full_dataset_id_range(
    valid_dataframe,
    temporary_csv,
    monkeypatch,
):

    second = valid_dataframe.copy(deep=True)

    second.loc[0, "source_record_id"] = "SRC000003"

    records = pd.concat(
        [valid_dataframe, second],
        ignore_index=True,
    )

    records.to_csv(
        temporary_csv,
        index=False,
    )

    monkeypatch.setattr(
        loader,
        "FULL_CSV",
        temporary_csv,
    )

    monkeypatch.setattr(
        loader,
        "EXPECTED_FULL_ROWS",
        2,
    )

    with pytest.raises(
        ValueError,
        match="Full dataset source ID range mismatch",
    ):

        loader.prepare_dataframe(
            temporary_csv,
            loader.INTEGRATION_DATABASE,
        )


# ==================================================
# 8. POSTGRESQL TEXT LENGTH VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "column, maximum",
    [
        ("InvoiceNo", 20),
        ("StockCode", 30),
    ],
)
def test_maximum_text_length_accepted(
    column,
    maximum,
    valid_dataframe,
    temporary_csv,
):

    valid_dataframe.loc[0, column] = "A" * maximum

    valid_dataframe.to_csv(
        temporary_csv,
        index=False,
    )

    result = loader.prepare_dataframe(
        temporary_csv,
        loader.INTEGRATION_DATABASE,
    )

    mapped_column = loader.COLUMN_MAPPING[column]

    assert len(result.loc[0, mapped_column]) == maximum


@pytest.mark.parametrize(
    "column, maximum",
    [
        ("InvoiceNo", 20),
        ("StockCode", 30),
    ],
)
def test_excessive_text_length_rejected(
    column,
    maximum,
    valid_dataframe,
    temporary_csv,
):

    valid_dataframe.loc[0, column] = "A" * (maximum + 1)

    valid_dataframe.to_csv(
        temporary_csv,
        index=False,
    )

    with pytest.raises(
        ValueError,
        match="exceeds maximum length",
    ):

        loader.prepare_dataframe(
            temporary_csv,
            loader.INTEGRATION_DATABASE,
        )


# ==================================================
# 9. MISSING TIMESTAMP VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "value",
    ["", "NaT"],
)
def test_missing_invoice_date(
    value,
    valid_dataframe,
    temporary_csv,
):

    valid_dataframe.loc[0, "InvoiceDate"] = value

    valid_dataframe.to_csv(
        temporary_csv,
        index=False,
    )

    with pytest.raises(
        ValueError,
        match="missing invoice dates",
    ):

        loader.prepare_dataframe(
            temporary_csv,
            loader.INTEGRATION_DATABASE,
        )
