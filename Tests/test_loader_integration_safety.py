
from unittest.mock import MagicMock

import pandas as pd
import pytest

import SRC.load_data as loader


# ==================================================
# 1. SAFE MOCKED ENVIRONMENT
# ==================================================

@pytest.fixture(autouse=True)
def safe_environment(monkeypatch):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        loader.INTEGRATION_DATABASE,
    )

    monkeypatch.setenv("DB_HOST", "mock-host")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_USER", "mock-user")
    monkeypatch.setenv("DB_PASSWORD", "mock-password")

    connect = MagicMock(
        side_effect=AssertionError(
            "Unexpected real database connection."
        )
    )

    monkeypatch.setattr(
        loader.psycopg,
        "connect",
        connect,
    )

    return connect


# ==================================================
# 2. DATABASE SAFETY TESTS
# ==================================================

def test_integration_database_allowed(
    safe_environment,
):

    connection = MagicMock()

    connection.info.dbname = (
        loader.INTEGRATION_DATABASE
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    assert loader.get_connection() is connection

    assert (
        safe_environment.call_args.kwargs["dbname"]
        == loader.INTEGRATION_DATABASE
    )


@pytest.mark.parametrize(
    "database_name",
    [
        "retail_analytics",
        "postgres",
        "unknown_database",
    ],
)
def test_unauthorized_database_rejected(
    monkeypatch,
    safe_environment,
    database_name,
):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        database_name,
    )

    with pytest.raises(
        ValueError,
        match="Safety stop",
    ):

        loader.get_connection()

    safe_environment.assert_not_called()


def test_integration_connection_mismatch(
    safe_environment,
):

    connection = MagicMock()

    connection.info.dbname = (
        loader.TEST_DATABASE
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    with pytest.raises(
        RuntimeError,
        match="Connected database verification failed",
    ):

        loader.get_connection()

    connection.close.assert_called_once()


# ==================================================
# 3. CSV PATH ISOLATION TESTS
# ==================================================

@pytest.mark.parametrize(
    "database_name, path",
    [
        (
            loader.TEST_DATABASE,
            loader.TEST_CSV,
        ),
        (
            loader.INTEGRATION_DATABASE,
            loader.FULL_CSV,
        ),
        (
            loader.INTEGRATION_DATABASE,
            loader.INTEGRATION_FIXTURE,
        ),
    ],
)
def test_authorized_csv_path(
    database_name,
    path,
):

    loader.validate_input_path(
        database_name,
        path,
    )


@pytest.mark.parametrize(
    "database_name, path",
    [
        (
            loader.TEST_DATABASE,
            loader.FULL_CSV,
        ),
        (
            loader.TEST_DATABASE,
            loader.INTEGRATION_FIXTURE,
        ),
        (
            loader.INTEGRATION_DATABASE,
            loader.TEST_CSV,
        ),
    ],
)
def test_unauthorized_csv_path(
    database_name,
    path,
):

    with pytest.raises(
        ValueError,
        match="CSV path is not permitted",
    ):

        loader.validate_input_path(
            database_name,
            path,
        )


def test_arbitrary_csv_rejected(tmp_path):

    with pytest.raises(
        ValueError,
        match="CSV path is not permitted",
    ):

        loader.validate_input_path(
            loader.INTEGRATION_DATABASE,
            tmp_path / "unknown.csv",
        )


# ==================================================
# 4. CUSTOMER ID VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("12345", 12345),
        ("12345.0", 12345),
        ("12345.000", 12345),
        ("", None),
        ("   ", None),
    ],
)
def test_valid_customer_id(
    value,
    expected,
):

    assert (
        loader.parse_customer_id(value)
        == expected
    )


@pytest.mark.parametrize(
    "value",
    [
        "invalid",
        "12345.5",
        "12A45",
        "-12345",
        "NaN",
        "1e5",
        "9223372036854775808",
    ],
)
def test_invalid_customer_id(value):

    with pytest.raises(ValueError):

        loader.parse_customer_id(value)


# ==================================================
# 5. BOOLEAN VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("True", True),
        ("False", False),
        ("1", True),
        ("0", False),
    ],
)
def test_valid_boolean(value, expected):

    assert (
        loader.parse_boolean(value)
        is expected
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        "unknown",
        "2",
    ],
)
def test_invalid_boolean(value):

    with pytest.raises(ValueError):

        loader.parse_boolean(value)


# ==================================================
# 6. CSV VALIDATION FIXTURE
# ==================================================

@pytest.fixture
def valid_dataframe():

    return pd.DataFrame(
        {
            "source_record_id": ["SRC000001"],
            "InvoiceNo": ["10001"],
            "StockCode": ["A001"],
            "Description": ["Test product"],
            "Quantity": [5],
            "InvoiceDate": [
                "2011-01-01 10:00:00"
            ],
            "UnitPrice": ["10.0000"],
            "CustomerID": ["12345"],
            "Country": ["United Kingdom"],
            "IsCancellation": [False],
            "HasMissingCustomerID": [False],
            "HasMissingDescription": [False],
            "HasNonPositiveQuantity": [False],
            "HasNonPositiveUnitPrice": [False],
            "LineAmount": ["50.0000"],
        }
    )


@pytest.fixture
def integration_csv(
    tmp_path,
    monkeypatch,
):

    path = (
        tmp_path
        / "retail_integration_batch.csv"
    )

    monkeypatch.setattr(
        loader,
        "INTEGRATION_FIXTURE",
        path,
    )

    monkeypatch.setattr(
        loader,
        "CSV_PATH",
        path,
    )

    return path


# ==================================================
# 7. EMPTY CSV AND NAMESPACE TESTS
# ==================================================

def test_empty_csv_rejected(
    valid_dataframe,
    integration_csv,
    safe_environment,
):

    valid_dataframe.iloc[0:0].to_csv(
        integration_csv,
        index=False,
    )

    with pytest.raises(
        ValueError,
        match="CSV contains no records",
    ):

        loader.main()

    safe_environment.assert_not_called()


def test_wrong_source_id_namespace(
    valid_dataframe,
    integration_csv,
    safe_environment,
):

    valid_dataframe.loc[
        0,
        "source_record_id",
    ] = "TEST000001"

    valid_dataframe.to_csv(
        integration_csv,
        index=False,
    )

    with pytest.raises(
        ValueError,
        match="source ID format",
    ):

        loader.main()

    safe_environment.assert_not_called()


def test_invalid_customer_id_rejected_before_connection(
    valid_dataframe,
    integration_csv,
    safe_environment,
):

    valid_dataframe.loc[
        0,
        "CustomerID",
    ] = "INVALID"

    valid_dataframe.to_csv(
        integration_csv,
        index=False,
    )

    with pytest.raises(
        ValueError,
        match="Invalid customer ID",
    ):

        loader.main()

    safe_environment.assert_not_called()


def test_full_dataset_row_count_guard(
    valid_dataframe,
    tmp_path,
    monkeypatch,
    safe_environment,
):

    path = tmp_path / "retail_cleaned.csv"

    valid_dataframe.to_csv(
        path,
        index=False,
    )

    monkeypatch.setattr(
        loader,
        "FULL_CSV",
        path,
    )

    monkeypatch.setattr(
        loader,
        "CSV_PATH",
        path,
    )

    with pytest.raises(
        ValueError,
        match="Full dataset row count mismatch",
    ):

        loader.main()

    safe_environment.assert_not_called()


# ==================================================
# 8. RECONCILIATION SAFETY TEST
# ==================================================

def test_missing_target_record_reconciliation(
    valid_dataframe,
    integration_csv,
    monkeypatch,
):

    valid_dataframe.to_csv(
        integration_csv,
        index=False,
    )

    connection = MagicMock()
    cursor = MagicMock()
    copy_operation = MagicMock()

    connection.__enter__.return_value = connection
    connection.__exit__.return_value = False

    connection.cursor.return_value.__enter__.return_value = (
        cursor
    )

    cursor.copy.return_value.__enter__.return_value = (
        copy_operation
    )

    cursor.fetchone.side_effect = [
        (1, 1, 1),
        (1, 0, 0),
        (2, 2, 2),
        (1,),
    ]

    monkeypatch.setattr(
        loader,
        "get_connection",
        MagicMock(return_value=connection),
    )

    with pytest.raises(
        ValueError,
        match="do not match the target",
    ):

        loader.main()

    final_sql = (
        cursor.execute.call_args_list[-1].args[0]
    )

    assert "LEFT JOIN" in final_sql

    assert (
        "target.source_record_id IS NULL"
        in final_sql
    )

    assert (
        connection.__exit__.call_args.args[0]
        is ValueError
    )
