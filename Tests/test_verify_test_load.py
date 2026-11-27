
import logging

from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pandas as pd
import psycopg
import pytest

import SRC.verify_test_load as verifier


# --------------------------------------------------
# 1. SAFE DATABASE ENVIRONMENT
# --------------------------------------------------

@pytest.fixture(autouse=True)
def safe_database_environment(monkeypatch):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        "retail_analytics_test",
    )

    monkeypatch.setenv("DB_HOST", "test-host")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "test-user")
    monkeypatch.setenv("DB_PASSWORD", "test-password")

    mocked_connect = MagicMock(
        side_effect=AssertionError(
            "Unexpected database connection attempt."
        )
    )

    monkeypatch.setattr(
        verifier.psycopg,
        "connect",
        mocked_connect,
    )

    return mocked_connect


# --------------------------------------------------
# 2. SYNTHETIC DATA FIXTURES
# --------------------------------------------------

@pytest.fixture
def valid_dataframe():

    return pd.DataFrame(
        {
            "source_record_id": [
                "TEST000001",
                "TEST000002",
            ],
            "InvoiceNo": ["10001", "10002"],
            "StockCode": ["A001", "A002"],
            "Description": [
                "Test Product A",
                "Test Product B",
            ],
            "Quantity": [5, 3],
            "InvoiceDate": [
                "2011-01-01 10:00:00",
                "2011-01-02 11:00:00",
            ],
            "UnitPrice": [10.0, 5.0],
            "CustomerID": [12345, None],
            "Country": [
                "United Kingdom",
                "United Kingdom",
            ],
            "IsCancellation": [False, False],
            "HasMissingCustomerID": [False, True],
            "HasMissingDescription": [False, False],
            "HasNonPositiveQuantity": [False, False],
            "HasNonPositiveUnitPrice": [False, False],
            "LineAmount": [50.0, 15.0],
        }
    )


@pytest.fixture
def valid_records():

    return {
        "TEST000001": (
            "TEST000001",
            "10001",
            "A001",
            "Test Product A",
            5,
            datetime(2011, 1, 1, 10, 0),
            Decimal("10.0000"),
            12345,
            "United Kingdom",
            False,
            False,
            False,
            False,
            False,
            Decimal("50.0000"),
        ),
        "TEST000002": (
            "TEST000002",
            "10002",
            "A002",
            "Test Product B",
            3,
            datetime(2011, 1, 2, 11, 0),
            Decimal("5.0000"),
            None,
            "United Kingdom",
            False,
            True,
            False,
            False,
            False,
            Decimal("15.0000"),
        ),
    }


@pytest.fixture
def write_csv(tmp_path, monkeypatch):

    csv_path = tmp_path / "retail_test.csv"

    monkeypatch.setattr(
        verifier,
        "TEST_CSV",
        csv_path,
    )

    monkeypatch.setenv(
        "CSV_PATH",
        str(csv_path),
    )

    def write(dataframe):

        dataframe.to_csv(
            csv_path,
            index=False,
        )

        return csv_path

    return write


# --------------------------------------------------
# 3. MOCK DATABASE FIXTURE
# --------------------------------------------------

@pytest.fixture
def mocked_database(monkeypatch):

    connection = MagicMock()
    cursor = MagicMock()

    connection.info.dbname = (
        "retail_analytics_test"
    )

    connection.read_only = True

    connection.__enter__.return_value = (
        connection
    )

    connection.__exit__.return_value = False

    connection.cursor.return_value.__enter__.return_value = (
        cursor
    )

    cursor.fetchone.return_value = ("on",)

    get_connection = MagicMock(
        return_value=connection
    )

    monkeypatch.setattr(
        verifier,
        "get_connection",
        get_connection,
    )

    return connection, cursor, get_connection


# --------------------------------------------------
# 4. DATABASE CONNECTION AND SAFETY TESTS
# --------------------------------------------------

@pytest.mark.parametrize(
    "database_name",
    [
        None,
        "retail_analytics",
    ],
    ids=[
        "missing-database",
        "production-database",
    ],
)
def test_unauthorized_database(
    monkeypatch,
    safe_database_environment,
    database_name,
):

    if database_name is None:

        monkeypatch.delenv(
            "PIPELINE_DB_NAME",
            raising=False,
        )

    else:

        monkeypatch.setenv(
            "PIPELINE_DB_NAME",
            database_name,
        )

    with pytest.raises(
        ValueError,
        match="Safety stop",
    ):

        verifier.get_connection()

    safe_database_environment.assert_not_called()


@pytest.mark.parametrize(
    "missing_setting",
    [
        "DB_HOST",
        "DB_USER",
        "DB_PASSWORD",
    ],
)
def test_missing_database_setting(
    monkeypatch,
    safe_database_environment,
    missing_setting,
):

    monkeypatch.delenv(
        missing_setting,
        raising=False,
    )

    with pytest.raises(
        ValueError,
        match=missing_setting,
    ):

        verifier.get_connection()

    safe_database_environment.assert_not_called()


def test_valid_read_only_connection(
    safe_database_environment,
):

    connection = MagicMock()

    connection.info.dbname = (
        "retail_analytics_test"
    )

    safe_database_environment.side_effect = None

    safe_database_environment.return_value = (
        connection
    )

    result = verifier.get_connection()

    assert result is connection
    assert connection.read_only is True

    safe_database_environment.assert_called_once_with(
        host="test-host",
        port="5432",
        dbname="retail_analytics_test",
        user="test-user",
        password="test-password",
        connect_timeout=10,
    )


def test_wrong_connected_database(
    safe_database_environment,
):

    connection = MagicMock()

    connection.info.dbname = (
        "retail_analytics"
    )

    safe_database_environment.side_effect = None

    safe_database_environment.return_value = (
        connection
    )

    with pytest.raises(
        RuntimeError,
        match="Connected database verification failed",
    ):

        verifier.get_connection()

    connection.close.assert_called_once()


def test_connection_failure(
    safe_database_environment,
):

    safe_database_environment.side_effect = (
        psycopg.OperationalError(
            "Simulated connection failure"
        )
    )

    with pytest.raises(
        psycopg.OperationalError,
        match="Simulated connection failure",
    ):

        verifier.get_connection()


# --------------------------------------------------
# 5. VALUE NORMALIZATION TESTS
# --------------------------------------------------

@pytest.mark.parametrize(
    "value",
    [None, float("nan")],
)
def test_normalize_missing_value(value):

    assert (
        verifier.normalize_value(
            "customer_id",
            value,
        )
        is None
    )


def test_normalize_decimal():

    result = verifier.normalize_value(
        "unit_price",
        "10.2500",
    )

    assert isinstance(result, Decimal)
    assert result == Decimal("10.2500")


def test_normalize_integer():

    result = verifier.normalize_value(
        "customer_id",
        "12345.0",
    )

    assert isinstance(result, int)
    assert result == 12345


def test_reject_fractional_integer():

    with pytest.raises(
        ValueError,
        match="Invalid integer value",
    ):

        verifier.normalize_value(
            "quantity",
            "3.5",
        )


@pytest.mark.parametrize(
    "value, expected",
    [
        ("true", True),
        (" 1 ", True),
        ("T", True),
        ("false", False),
        ("0", False),
        (" F ", False),
    ],
)
def test_normalize_boolean(value, expected):

    result = verifier.normalize_value(
        "is_cancellation",
        value,
    )

    assert result is expected


def test_reject_invalid_boolean():

    with pytest.raises(
        ValueError,
        match="Invalid boolean value",
    ):

        verifier.normalize_value(
            "is_cancellation",
            "unknown",
        )


def test_normalize_timestamp():

    result = verifier.normalize_value(
        "invoice_date",
        "2011-01-01 10:00:00",
    )

    assert result == datetime(
        2011, 1, 1, 10, 0
    )


# --------------------------------------------------
# 6. SOURCE CSV VALIDATION TESTS
# --------------------------------------------------

def test_unauthorized_csv_path(
    tmp_path,
    monkeypatch,
    write_csv,
):

    monkeypatch.setenv(
        "CSV_PATH",
        str(tmp_path / "unauthorized.csv"),
    )

    with pytest.raises(
        ValueError,
        match="Safety stop",
    ):

        verifier.read_expected_records()


def test_missing_csv(write_csv):

    with pytest.raises(
        FileNotFoundError,
        match="Synthetic test CSV not found",
    ):

        verifier.read_expected_records()


def test_missing_required_column(
    valid_dataframe,
    write_csv,
):

    dataframe = valid_dataframe.drop(
        columns=["Quantity"]
    )

    write_csv(dataframe)

    with pytest.raises(
        ValueError,
        match="CSV missing columns",
    ):

        verifier.read_expected_records()


def test_empty_csv(
    valid_dataframe,
    write_csv,
):

    write_csv(valid_dataframe.iloc[0:0])

    with pytest.raises(
        ValueError,
        match="Synthetic CSV is empty",
    ):

        verifier.read_expected_records()


def test_missing_source_id(
    valid_dataframe,
    write_csv,
):

    valid_dataframe.loc[
        0,
        "source_record_id",
    ] = None

    write_csv(valid_dataframe)

    with pytest.raises(
        ValueError,
        match="missing source IDs",
    ):

        verifier.read_expected_records()


def test_blank_source_id(
    valid_dataframe,
    write_csv,
):

    valid_dataframe.loc[
        0,
        "source_record_id",
    ] = "   "

    write_csv(valid_dataframe)

    with pytest.raises(
        ValueError,
        match="blank source IDs",
    ):

        verifier.read_expected_records()


def test_duplicate_source_id(
    valid_dataframe,
    write_csv,
):

    valid_dataframe.loc[
        1,
        "source_record_id",
    ] = "TEST000001"

    write_csv(valid_dataframe)

    with pytest.raises(
        ValueError,
        match="duplicate source IDs",
    ):

        verifier.read_expected_records()


def test_valid_source_csv(
    valid_dataframe,
    valid_records,
    write_csv,
):

    write_csv(valid_dataframe)

    result = verifier.read_expected_records()

    assert result == valid_records


# --------------------------------------------------
# 7. DATABASE RECORD VALIDATION TESTS
# --------------------------------------------------

def test_non_read_only_transaction(
    mocked_database,
):

    connection, cursor, get_connection = (
        mocked_database
    )

    cursor.fetchone.return_value = ("off",)

    with pytest.raises(
        RuntimeError,
        match="not read-only",
    ):

        verifier.read_actual_records()

    cursor.fetchall.assert_not_called()

    cursor.execute.assert_called_once_with(
        "SHOW transaction_read_only;"
    )


@pytest.mark.parametrize(
    "source_id",
    [None, "   "],
)
def test_invalid_database_source_id(
    mocked_database,
    valid_records,
    source_id,
):

    connection, cursor, get_connection = (
        mocked_database
    )

    record = list(
        valid_records["TEST000001"]
    )

    record[0] = source_id

    cursor.fetchall.return_value = [
        tuple(record)
    ]

    with pytest.raises(
        ValueError,
        match="missing or blank source IDs",
    ):

        verifier.read_actual_records()


def test_duplicate_database_source_id(
    mocked_database,
    valid_records,
):

    connection, cursor, get_connection = (
        mocked_database
    )

    record = valid_records["TEST000001"]

    cursor.fetchall.return_value = [
        record,
        record,
    ]

    with pytest.raises(
        ValueError,
        match="Duplicate database source ID",
    ):

        verifier.read_actual_records()


def test_empty_database(
    mocked_database,
):

    connection, cursor, get_connection = (
        mocked_database
    )

    cursor.fetchall.return_value = []

    assert verifier.read_actual_records() == {}


def test_valid_database_records(
    mocked_database,
    valid_records,
):

    connection, cursor, get_connection = (
        mocked_database
    )

    cursor.fetchall.return_value = list(
        valid_records.values()
    )

    result = verifier.read_actual_records()

    assert result == valid_records

    executed_sql = [
        call.args[0].strip().upper()
        for call in cursor.execute.call_args_list
    ]

    assert len(executed_sql) == 2

    assert executed_sql[0] == (
        "SHOW TRANSACTION_READ_ONLY;"
    )

    assert executed_sql[1].startswith("SELECT")

    assert (
        "FROM PUBLIC.RETAIL_TRANSACTIONS"
        in executed_sql[1]
    )


# --------------------------------------------------
# 8. RECONCILIATION TESTS
# --------------------------------------------------

def test_successful_reconciliation(
    valid_records,
    monkeypatch,
    caplog,
):

    monkeypatch.setattr(
        verifier,
        "read_expected_records",
        MagicMock(return_value=valid_records),
    )

    monkeypatch.setattr(
        verifier,
        "read_actual_records",
        MagicMock(return_value=valid_records.copy()),
    )

    with caplog.at_level(logging.INFO):

        verifier.main()

    assert "Expected records: 2" in caplog.text
    assert "Actual records: 2" in caplog.text
    assert "Missing source IDs: 0" in caplog.text
    assert "Unexpected source IDs: 0" in caplog.text
    assert "Column value mismatches: 0" in caplog.text
    assert "Status: SUCCESS" in caplog.text


@pytest.mark.parametrize(
    "scenario",
    [
        "missing-record",
        "unexpected-record",
        "different-source-id",
        "quantity-mismatch",
        "decimal-mismatch",
    ],
)
def test_reconciliation_failure(
    valid_records,
    monkeypatch,
    caplog,
    scenario,
):

    expected = valid_records.copy()
    actual = valid_records.copy()

    if scenario == "missing-record":

        actual.pop("TEST000002")

    elif scenario == "unexpected-record":

        record = list(
            actual["TEST000001"]
        )

        record[0] = "TEST000003"

        actual["TEST000003"] = tuple(record)

    elif scenario == "different-source-id":

        record = list(
            actual.pop("TEST000002")
        )

        record[0] = "TEST000003"

        actual["TEST000003"] = tuple(record)

    elif scenario == "quantity-mismatch":

        record = list(
            actual["TEST000001"]
        )

        index = verifier.ALL_COLUMNS.index(
            "quantity"
        )

        record[index] = 999

        actual["TEST000001"] = tuple(record)

    elif scenario == "decimal-mismatch":

        record = list(
            actual["TEST000001"]
        )

        index = verifier.ALL_COLUMNS.index(
            "line_amount"
        )

        record[index] = Decimal("50.0001")

        actual["TEST000001"] = tuple(record)

    monkeypatch.setattr(
        verifier,
        "read_expected_records",
        MagicMock(return_value=expected),
    )

    monkeypatch.setattr(
        verifier,
        "read_actual_records",
        MagicMock(return_value=actual),
    )

    with caplog.at_level(logging.INFO):

        with pytest.raises(
            ValueError,
            match="Source-to-target reconciliation failed",
        ):

            verifier.main()

    assert "Status: SUCCESS" not in caplog.text

    if scenario == "quantity-mismatch":

        assert "Column=quantity" in caplog.text

    elif scenario == "decimal-mismatch":

        assert "Column=line_amount" in caplog.text

    elif scenario == "missing-record":

        assert "Missing source IDs: 1" in caplog.text

    elif scenario == "unexpected-record":

        assert "Unexpected source IDs: 1" in caplog.text

    elif scenario == "different-source-id":

        assert "Missing source IDs: 1" in caplog.text
        assert "Unexpected source IDs: 1" in caplog.text
