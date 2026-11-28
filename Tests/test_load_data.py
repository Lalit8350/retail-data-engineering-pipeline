import logging

from unittest.mock import MagicMock

import pandas as pd
import psycopg
import pytest

import SRC.load_data as loader


# --------------------------------------------------
# 1. DATABASE CONFIGURATION FIXTURE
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
        loader.psycopg,
        "connect",
        mocked_connect,
    )

    return mocked_connect


# --------------------------------------------------
# 2. SYNTHETIC CSV FIXTURE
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
def write_csv(tmp_path, monkeypatch):

    csv_path = tmp_path / "retail_test.csv"

    monkeypatch.setattr(
        loader,
        "TEST_CSV",
        csv_path,
    )

    monkeypatch.setattr(
        loader,
        "CSV_PATH",
        csv_path,
    )

    def write(dataframe):

        dataframe.to_csv(
            csv_path,
            index=False,
        )

        return csv_path

    return write


# --------------------------------------------------
# 3. MOCK POSTGRESQL FIXTURE
# --------------------------------------------------

@pytest.fixture
def mocked_database(monkeypatch):

    connection = MagicMock()
    cursor = MagicMock()
    copy_operation = MagicMock()

    connection.info.dbname = (
        "retail_analytics_test"
    )

    connection.__enter__.return_value = (
        connection
    )

    connection.__exit__.return_value = False

    connection.cursor.return_value.__enter__.return_value = (
        cursor
    )

    cursor.copy.return_value.__enter__.return_value = (
        copy_operation
    )

    get_connection = MagicMock(
        return_value=connection
    )

    monkeypatch.setattr(
        loader,
        "get_connection",
        get_connection,
    )

    return (
        connection,
        cursor,
        copy_operation,
        get_connection,
    )


# --------------------------------------------------
# 4. DATABASE CONNECTION AND SAFETY TESTS
# --------------------------------------------------

def test_missing_pipeline_database(
    monkeypatch,
    safe_database_environment,
):

    monkeypatch.delenv(
        "PIPELINE_DB_NAME",
        raising=False,
    )

    with pytest.raises(
        ValueError,
        match="PIPELINE_DB_NAME is not set",
    ):

        loader.get_connection()

    safe_database_environment.assert_not_called()


def test_production_database_rejected(
    monkeypatch,
    safe_database_environment,
):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        "retail_analytics",
    )

    with pytest.raises(
        ValueError,
        match="Safety stop",
    ):

        loader.get_connection()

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

        loader.get_connection()

    safe_database_environment.assert_not_called()


def test_valid_database_connection(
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

    result = loader.get_connection()

    assert result is connection

    safe_database_environment.assert_called_once_with(
        host="test-host",
        port="5432",
        dbname="retail_analytics_test",
        user="test-user",
        password="test-password",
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

        loader.get_connection()

    connection.close.assert_called_once()


def test_database_connection_failure(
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

        loader.get_connection()


# --------------------------------------------------
# 5. CSV INPUT VALIDATION TESTS
# --------------------------------------------------

def test_missing_csv(
    tmp_path,
    monkeypatch,
    safe_database_environment,
):

    monkeypatch.setattr(
        loader,
        "CSV_PATH",
        tmp_path / "missing.csv",
    )

    with pytest.raises(
        FileNotFoundError,
        match="Input CSV not found",
    ):

        loader.main()

    safe_database_environment.assert_not_called()


def test_missing_required_column(
    valid_dataframe,
    write_csv,
    safe_database_environment,
):

    dataframe = valid_dataframe.drop(
        columns=["Quantity"]
    )

    write_csv(dataframe)

    with pytest.raises(
        ValueError,
        match="CSV missing columns",
    ):

        loader.main()

    safe_database_environment.assert_not_called()


def test_missing_source_id(
    valid_dataframe,
    write_csv,
    safe_database_environment,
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

        loader.main()

    safe_database_environment.assert_not_called()


def test_blank_source_id(
    valid_dataframe,
    write_csv,
    safe_database_environment,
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

        loader.main()

    safe_database_environment.assert_not_called()


def test_duplicate_source_ids(
    valid_dataframe,
    write_csv,
    safe_database_environment,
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

        loader.main()

    safe_database_environment.assert_not_called()


def test_invalid_invoice_date(
    valid_dataframe,
    write_csv,
    safe_database_environment,
):

    valid_dataframe.loc[
        0,
        "InvoiceDate",
    ] = "invalid-date"

    write_csv(valid_dataframe)

    with pytest.raises(ValueError):

        loader.main()

    safe_database_environment.assert_not_called()


# --------------------------------------------------
# 6. SUCCESSFUL INCREMENTAL LOADING TESTS
# --------------------------------------------------

@pytest.mark.parametrize(
    "classification, expected_total",
    [
        ((2, 0, 0), 2),
        ((1, 1, 0), 3),
        ((0, 0, 2), 2),
    ],
    ids=[
        "initial-insert",
        "incremental-update",
        "idempotent-rerun",
    ],
)
def test_successful_incremental_load(
    valid_dataframe,
    write_csv,
    mocked_database,
    classification,
    expected_total,
    caplog,
):

    write_csv(valid_dataframe)

    (
        connection,
        cursor,
        copy_operation,
        get_connection,
    ) = mocked_database

    cursor.fetchone.side_effect = [
        (2, 2, 2),
        classification,
        (
            expected_total,
            expected_total,
            expected_total,
        ),
        (0,),
    ]

    with caplog.at_level(logging.INFO):

        loader.main()

    get_connection.assert_called_once()

    assert copy_operation.write_row.call_count == 2

    records = [
        call.args[0]
        for call in
        copy_operation.write_row.call_args_list
    ]

    assert records[0][0] == "TEST000001"
    assert records[1][0] == "TEST000002"

    customer_index = loader.ALL_COLUMNS.index(
        "customer_id"
    )

    assert records[0][customer_index] == 12345
    assert records[1][customer_index] is None

    executed_sql = [
        call.args[0]
        for call in cursor.execute.call_args_list
    ]

    assert any(
        "ON CONFLICT (source_record_id)" in sql
        for sql in executed_sql
    )

    assert not any(
        "DELETE FROM" in sql.upper()
        for sql in executed_sql
    )

    inserted, updated, skipped = classification

    assert f"Inserted: {inserted}" in caplog.text
    assert f"Updated: {updated}" in caplog.text
    assert f"Skipped: {skipped}" in caplog.text

    assert (
        f"Total target records: {expected_total}"
        in caplog.text
    )

    connection.__exit__.assert_called_once_with(
        None,
        None,
        None,
    )


# --------------------------------------------------
# 7. STAGING AND TARGET VALIDATION TESTS
# --------------------------------------------------

@pytest.mark.parametrize(
    "database_results, expected_error",
    [
        (
            [(1, 1, 1)],
            "Staging count mismatch",
        ),
        (
            [(2, 1, 2)],
            "Staging contains duplicate",
        ),
        (
            [(2, 2, 1)],
            "Staging contains duplicate",
        ),
        (
            [(2, 2, 2), (1, 0, 0)],
            "Classification count mismatch",
        ),
        (
            [
                (2, 2, 2),
                (2, 0, 0),
                (2, 1, 2),
            ],
            "Target source ID integrity",
        ),
        (
            [
                (2, 2, 2),
                (2, 0, 0),
                (1, 1, 1),
            ],
            "Target has 1 records",
        ),
        (
            [
                (2, 2, 2),
                (2, 0, 0),
                (2, 2, 2),
                (1,),
            ],
            "do not match the target",
        ),
    ],
    ids=[
        "staging-count-mismatch",
        "duplicate-staging-ids",
        "missing-staging-ids",
        "classification-mismatch",
        "target-integrity-failure",
        "target-count-mismatch",
        "target-value-mismatch",
    ],
)
def test_database_validation_failure(
    valid_dataframe,
    write_csv,
    mocked_database,
    database_results,
    expected_error,
):

    write_csv(valid_dataframe)

    (
        connection,
        cursor,
        copy_operation,
        get_connection,
    ) = mocked_database

    cursor.fetchone.side_effect = (
        database_results
    )

    with pytest.raises(
        ValueError,
        match=expected_error,
    ):

        loader.main()

    connection.__exit__.assert_called_once()

    exception_type = (
        connection.__exit__.call_args.args[0]
    )

    assert exception_type is ValueError


# --------------------------------------------------
# 8. TRANSACTION FAILURE PROPAGATION
# --------------------------------------------------

def test_copy_failure_propagates(
    valid_dataframe,
    write_csv,
    mocked_database,
):

    write_csv(valid_dataframe)

    (
        connection,
        cursor,
        copy_operation,
        get_connection,
    ) = mocked_database

    copy_operation.write_row.side_effect = (
        psycopg.errors.CheckViolation(
            "Simulated constraint violation"
        )
    )

    with pytest.raises(
        psycopg.errors.CheckViolation,
        match="Simulated constraint violation",
    ):

        loader.main()

    connection.__exit__.assert_called_once()

    exception_type = (
        connection.__exit__.call_args.args[0]
    )

    assert (
        exception_type
        is psycopg.errors.CheckViolation
    )

    cursor.fetchone.assert_not_called()

    executed_sql = [
        call.args[0]
        for call in cursor.execute.call_args_list
    ]

    assert not any(
        "INSERT INTO" in sql.upper()
        for sql in executed_sql
    )
