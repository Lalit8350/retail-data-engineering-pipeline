
import csv

from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock, PropertyMock

import pytest

from SRC import verify_integration_load as verifier


# ==================================================
# 1. SAFE TEST ENVIRONMENT
# ==================================================

@pytest.fixture(autouse=True)
def safe_environment(monkeypatch):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        verifier.INTEGRATION_DATABASE,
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
        verifier.psycopg,
        "connect",
        connect,
    )

    return connect


# ==================================================
# 2. SAMPLE RECORD FIXTURES
# ==================================================

@pytest.fixture
def sample_csv_row():

    return {
        "source_record_id": "SRC000001",
        "InvoiceNo": "10001",
        "StockCode": "A001",
        "Description": "Test product",
        "Quantity": "5",
        "InvoiceDate": "2011-01-01 10:00:00",
        "UnitPrice": "10.0000",
        "CustomerID": "12345",
        "Country": "United Kingdom",
        "IsCancellation": "False",
        "HasMissingCustomerID": "False",
        "HasMissingDescription": "False",
        "HasNonPositiveQuantity": "False",
        "HasNonPositiveUnitPrice": "False",
        "LineAmount": "50.0000",
    }


@pytest.fixture
def sample_record():

    return (
        "SRC000001",
        "10001",
        "A001",
        "Test product",
        5,
        datetime(2011, 1, 1, 10, 0, 0),
        Decimal("10.0000"),
        12345,
        "United Kingdom",
        False,
        False,
        False,
        False,
        False,
        Decimal("50.0000"),
    )


@pytest.fixture
def csv_file(tmp_path, monkeypatch):

    path = tmp_path / "retail_cleaned.csv"

    monkeypatch.setattr(
        verifier,
        "CSV_PATH",
        path,
    )

    return path


def write_csv(path, rows, fieldnames=None):

    if fieldnames is None:
        fieldnames = verifier.CSV_COLUMNS

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )

        writer.writeheader()
        writer.writerows(rows)


def change_id(record, source_id):

    return (source_id, *record[1:])


def change_field(record, column, value):

    modified = list(record)

    index = verifier.CSV_COLUMNS.index(column)

    modified[index] = value

    return tuple(modified)


# ==================================================
# 3. DATABASE CONNECTION SAFETY
# ==================================================

def test_valid_database_connection(safe_environment):

    connection = MagicMock()

    connection.info.dbname = (
        verifier.INTEGRATION_DATABASE
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    result = verifier.get_connection()

    assert result is connection

    assert connection.read_only is True

    assert connection.isolation_level == (
        verifier.psycopg.IsolationLevel.REPEATABLE_READ
    )

    safe_environment.assert_called_once_with(
        host="mock-host",
        port="5432",
        dbname=verifier.INTEGRATION_DATABASE,
        user="mock-user",
        password="mock-password",
        connect_timeout=10,
    )


@pytest.mark.parametrize(
    "database_name",
    [
        None,
        "",
        "retail_analytics",
        "retail_analytics_test",
        "postgres",
        "unknown_database",
    ],
)
def test_unauthorized_database(
    database_name,
    monkeypatch,
    safe_environment,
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

    safe_environment.assert_not_called()


@pytest.mark.parametrize(
    "setting",
    [
        "DB_HOST",
        "DB_USER",
        "DB_PASSWORD",
    ],
)
def test_missing_database_settings(
    setting,
    monkeypatch,
    safe_environment,
):

    monkeypatch.delenv(
        setting,
        raising=False,
    )

    with pytest.raises(
        ValueError,
        match="Missing database settings",
    ):

        verifier.get_connection()

    safe_environment.assert_not_called()


def test_default_database_port(
    monkeypatch,
    safe_environment,
):

    monkeypatch.delenv(
        "DB_PORT",
        raising=False,
    )

    connection = MagicMock()

    connection.info.dbname = (
        verifier.INTEGRATION_DATABASE
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    verifier.get_connection()

    assert (
        safe_environment.call_args.kwargs["port"]
        == "5432"
    )


def test_connection_database_mismatch(
    safe_environment,
):

    connection = MagicMock()

    connection.info.dbname = "retail_analytics"

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    with pytest.raises(
        RuntimeError,
        match="Connected database verification failed",
    ):

        verifier.get_connection()

    connection.close.assert_called_once()


def test_connection_configuration_failure(
    safe_environment,
):

    connection = MagicMock()

    connection.info.dbname = (
        verifier.INTEGRATION_DATABASE
    )

    type(connection).read_only = PropertyMock(
        side_effect=RuntimeError(
            "Read-only configuration failed"
        )
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    with pytest.raises(
        RuntimeError,
        match="Read-only configuration failed",
    ):

        verifier.get_connection()

    connection.close.assert_called_once()


# ==================================================
# 4. VALUE NORMALIZATION
# ==================================================

@pytest.mark.parametrize(
    "column, value, expected",
    [
        ("InvoiceNo", "10001", "10001"),
        ("StockCode", "A001", "A001"),
        ("Description", "", None),
        ("Description", " Product ", " Product "),
        ("Country", "", None),
        ("Country", "United Kingdom", "United Kingdom"),
        ("IsCancellation", "True", True),
        ("IsCancellation", "False", False),
        ("IsCancellation", " TRUE ", True),
        ("HasMissingCustomerID", "false", False),
        ("HasMissingDescription", "true", True),
        ("HasNonPositiveQuantity", "false", False),
        ("HasNonPositiveUnitPrice", "true", True),
        ("UnitPrice", "2.5500", Decimal("2.5500")),
        ("LineAmount", "-15.3000", Decimal("-15.3000")),
        ("Quantity", "5", 5),
        ("Quantity", "-5", -5),
        ("Quantity", "0", 0),
        ("CustomerID", "", None),
        ("CustomerID", "   ", None),
        ("CustomerID", "12345", 12345),
        ("CustomerID", "12345.0", 12345),
        (
            "InvoiceDate",
            "2011-01-01 10:00:00",
            datetime(2011, 1, 1, 10, 0, 0),
        ),
    ],
)
def test_valid_normalization(
    column,
    value,
    expected,
):

    result = verifier.normalize_csv_value(
        column,
        value,
    )

    assert result == expected

    assert type(result) is type(expected)


@pytest.mark.parametrize(
    "column, value",
    [
        ("IsCancellation", "invalid"),
        ("IsCancellation", "1"),
        ("IsCancellation", ""),
        ("UnitPrice", "NaN"),
        ("UnitPrice", "Infinity"),
        ("LineAmount", "-Infinity"),
        ("CustomerID", "-1"),
        ("CustomerID", "123.5"),
        ("CustomerID", "NaN"),
        ("CustomerID", "Infinity"),
        ("Quantity", "invalid"),
        ("Quantity", "1.5"),
        ("InvoiceDate", "invalid"),
        ("UnknownColumn", "value"),
    ],
)
def test_invalid_normalization(
    column,
    value,
):

    with pytest.raises(ValueError):

        verifier.normalize_csv_value(
            column,
            value,
        )


# ==================================================
# 5. FIELD COMPARISON
# ==================================================

@pytest.mark.parametrize(
    "column, expected, actual, result",
    [
        (
            "UnitPrice",
            Decimal("10.0000"),
            Decimal("10.0000"),
            True,
        ),
        (
            "UnitPrice",
            Decimal("10.00000001"),
            Decimal("10.0000"),
            True,
        ),
        (
            "UnitPrice",
            Decimal("10.00000002"),
            Decimal("10.0000"),
            False,
        ),
        (
            "LineAmount",
            Decimal("50.0000"),
            Decimal("51.0000"),
            False,
        ),
        (
            "UnitPrice",
            Decimal("10.0000"),
            None,
            False,
        ),
        ("Quantity", 5, 5, True),
        ("Quantity", 5, 6, False),
        ("Description", None, None, True),
        ("Description", "Product", None, False),
        ("Description", "Product", "product", False),
        ("IsCancellation", True, False, False),
    ],
)
def test_values_match(
    column,
    expected,
    actual,
    result,
):

    assert verifier.values_match(
        column,
        expected,
        actual,
    ) is result


# ==================================================
# 6. CSV STREAMING AND VALIDATION
# ==================================================

def test_valid_csv_stream(
    csv_file,
    sample_csv_row,
    sample_record,
):

    write_csv(
        csv_file,
        [sample_csv_row],
    )

    assert list(
        verifier.iter_csv_records()
    ) == [sample_record]


def test_multiple_csv_records(
    csv_file,
    sample_csv_row,
):

    second = sample_csv_row.copy()

    second["source_record_id"] = "SRC000002"

    write_csv(
        csv_file,
        [sample_csv_row, second],
    )

    records = list(
        verifier.iter_csv_records()
    )

    assert len(records) == 2

    assert records[0][0] == "SRC000001"
    assert records[1][0] == "SRC000002"


def test_missing_csv_file(csv_file):

    with pytest.raises(
        FileNotFoundError,
        match="Source CSV not found",
    ):

        list(verifier.iter_csv_records())


def test_empty_csv_file(csv_file):

    csv_file.write_text(
        "",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="CSV has no header",
    ):

        list(verifier.iter_csv_records())


def test_duplicate_csv_headers(csv_file):

    headers = (
        verifier.CSV_COLUMNS
        + ["Quantity"]
    )

    csv_file.write_text(
        ",".join(headers) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="duplicate headers",
    ):

        list(verifier.iter_csv_records())


def test_missing_csv_column(csv_file):

    headers = [
        column
        for column in verifier.CSV_COLUMNS
        if column != "Quantity"
    ]

    csv_file.write_text(
        ",".join(headers) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ValueError,
        match="CSV missing columns",
    ):

        list(verifier.iter_csv_records())


@pytest.mark.parametrize(
    "extra_field",
    [True, False],
)
def test_malformed_csv_row(
    csv_file,
    sample_csv_row,
    extra_field,
):

    values = [
        sample_csv_row[column]
        for column in verifier.CSV_COLUMNS
    ]

    if extra_field:

        values.append("unexpected")

    else:

        values.pop()

    with csv_file.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:

        writer = csv.writer(file)

        writer.writerow(verifier.CSV_COLUMNS)
        writer.writerow(values)

    with pytest.raises(
        ValueError,
        match="Malformed CSV row",
    ):

        list(verifier.iter_csv_records())


@pytest.mark.parametrize(
    "source_id",
    [
        "",
        "TEST000001",
        "SRC000002",
        "SRC999999",
    ],
)
def test_invalid_csv_source_sequence(
    csv_file,
    sample_csv_row,
    source_id,
):

    sample_csv_row["source_record_id"] = source_id

    write_csv(
        csv_file,
        [sample_csv_row],
    )

    with pytest.raises(
        ValueError,
        match="CSV source ID sequence mismatch",
    ):

        list(verifier.iter_csv_records())


def test_header_only_csv(csv_file):

    write_csv(csv_file, [])

    assert list(
        verifier.iter_csv_records()
    ) == []


# ==================================================
# 7. DATABASE STREAM VALIDATION
# ==================================================

def test_valid_database_stream(sample_record):

    records = [
        sample_record,
        change_id(sample_record, "SRC000002"),
    ]

    assert list(
        verifier.iter_database_records(records)
    ) == records


@pytest.mark.parametrize(
    "source_id",
    [
        None,
        "",
        "TEST000001",
        "SRC123",
        "SRCABCDEF",
    ],
)
def test_invalid_database_source_id(
    sample_record,
    source_id,
):

    records = [
        change_id(sample_record, source_id)
    ]

    with pytest.raises(
        ValueError,
        match="Invalid database source ID",
    ):

        list(
            verifier.iter_database_records(records)
        )


@pytest.mark.parametrize(
    "ids",
    [
        ["SRC000001", "SRC000001"],
        ["SRC000002", "SRC000001"],
    ],
)
def test_duplicate_or_unordered_database_ids(
    sample_record,
    ids,
):

    records = [
        change_id(sample_record, source_id)
        for source_id in ids
    ]

    with pytest.raises(
        ValueError,
        match="Duplicate or unordered database",
    ):

        list(
            verifier.iter_database_records(records)
        )


def test_empty_database_stream():

    assert list(
        verifier.iter_database_records([])
    ) == []


# ==================================================
# 8. RECONCILIATION ENGINE
# ==================================================

def test_perfect_reconciliation(sample_record):

    stats = verifier.reconcile(
        [sample_record],
        [sample_record],
    )

    assert stats == {
        "source_records": 1,
        "database_records": 1,
        "matched_ids": 1,
        "missing_ids": 0,
        "unexpected_ids": 0,
        "mismatched_records": 0,
        "field_mismatches": 0,
        "field_comparisons": 14,
    }


def test_missing_database_record(sample_record):

    stats = verifier.reconcile(
        [sample_record],
        [],
    )

    assert stats["source_records"] == 1
    assert stats["database_records"] == 0
    assert stats["missing_ids"] == 1
    assert stats["matched_ids"] == 0


def test_unexpected_database_record(sample_record):

    stats = verifier.reconcile(
        [],
        [sample_record],
    )

    assert stats["source_records"] == 0
    assert stats["database_records"] == 1
    assert stats["unexpected_ids"] == 1


def test_single_field_mismatch(sample_record):

    changed = change_field(
        sample_record,
        "Quantity",
        99,
    )

    stats = verifier.reconcile(
        [sample_record],
        [changed],
    )

    assert stats["matched_ids"] == 1
    assert stats["mismatched_records"] == 1
    assert stats["field_mismatches"] == 1
    assert stats["field_comparisons"] == 14


def test_multiple_field_mismatches(sample_record):

    changed = change_field(
        sample_record,
        "Quantity",
        99,
    )

    changed = change_field(
        changed,
        "LineAmount",
        Decimal("990.0000"),
    )

    stats = verifier.reconcile(
        [sample_record],
        [changed],
    )

    assert stats["mismatched_records"] == 1
    assert stats["field_mismatches"] == 2


def test_mixed_reconciliation(sample_record):

    source = [
        change_id(sample_record, "SRC000001"),
        change_id(sample_record, "SRC000002"),
        change_id(sample_record, "SRC000004"),
    ]

    database = [
        change_id(sample_record, "SRC000001"),
        change_id(sample_record, "SRC000003"),
        change_field(
            change_id(sample_record, "SRC000004"),
            "Quantity",
            99,
        ),
    ]

    stats = verifier.reconcile(
        source,
        database,
    )

    assert stats == {
        "source_records": 3,
        "database_records": 3,
        "matched_ids": 2,
        "missing_ids": 1,
        "unexpected_ids": 1,
        "mismatched_records": 1,
        "field_mismatches": 1,
        "field_comparisons": 28,
    }


def test_empty_reconciliation():

    stats = verifier.reconcile([], [])

    assert all(
        value == 0
        for value in stats.values()
    )


def test_error_reporting_limit(
    sample_record,
    monkeypatch,
):

    logger = MagicMock()

    monkeypatch.setattr(
        verifier,
        "logger",
        logger,
    )

    monkeypatch.setattr(
        verifier,
        "MAX_REPORTED_ERRORS",
        2,
    )

    records = [
        change_id(
            sample_record,
            f"SRC{index:06d}",
        )
        for index in range(1, 6)
    ]

    stats = verifier.reconcile(
        records,
        [],
    )

    assert stats["missing_ids"] == 5

    assert logger.error.call_count == 2


def test_numeric_tolerance_reconciliation(
    sample_record,
):

    changed = change_field(
        sample_record,
        "LineAmount",
        Decimal("50.00000001"),
    )

    stats = verifier.reconcile(
        [sample_record],
        [changed],
    )

    assert stats["field_mismatches"] == 0
    assert stats["mismatched_records"] == 0


# ==================================================
# 9. MOCKED MAIN PIPELINE
# ==================================================

@pytest.fixture
def mocked_pipeline(
    monkeypatch,
    sample_record,
    sample_csv_row,
    csv_file,
):

    write_csv(
        csv_file,
        [sample_csv_row],
    )

    connection = MagicMock()
    regular_cursor = MagicMock()
    named_cursor = MagicMock()

    connection.__enter__.return_value = connection
    connection.__exit__.return_value = False

    regular_cursor.__enter__.return_value = (
        regular_cursor
    )

    named_cursor.__enter__.return_value = (
        named_cursor
    )

    regular_cursor.fetchone.side_effect = [
        (
            verifier.INTEGRATION_DATABASE,
            "on",
            "repeatable read",
        ),
        (1, 1, 1),
    ]

    named_cursor.__iter__.return_value = [
        sample_record
    ]

    connection.cursor.side_effect = (
        lambda *args, **kwargs:
        named_cursor
        if "name" in kwargs
        else regular_cursor
    )

    monkeypatch.setattr(
        verifier,
        "get_connection",
        MagicMock(return_value=connection),
    )

    monkeypatch.setattr(
        verifier,
        "EXPECTED_ROWS",
        1,
    )

    return (
        connection,
        regular_cursor,
        named_cursor,
    )


def test_main_success(mocked_pipeline):

    connection, regular, named = mocked_pipeline

    verifier.main()

    assert named.itersize == verifier.FETCH_SIZE

    sql = named.execute.call_args.args[0]

    assert "ORDER BY source_record_id" in sql

    connection.cursor.assert_any_call(
        name="integration_reconciliation_cursor"
    )

    assert regular.execute.call_count == 2


@pytest.mark.parametrize(
    "database, read_only, isolation",
    [
        (
            "retail_analytics",
            "on",
            "repeatable read",
        ),
        (
            verifier.INTEGRATION_DATABASE,
            "off",
            "repeatable read",
        ),
        (
            verifier.INTEGRATION_DATABASE,
            "on",
            "read committed",
        ),
    ],
)
def test_main_database_safety_failure(
    mocked_pipeline,
    database,
    read_only,
    isolation,
):

    connection, regular, named = mocked_pipeline

    regular.fetchone.side_effect = [
        (database, read_only, isolation),
    ]

    with pytest.raises(
        RuntimeError,
        match="Database safety verification failed",
    ):

        verifier.main()

    named.execute.assert_not_called()


@pytest.mark.parametrize(
    "counts",
    [
        (2, 1, 1),
        (2, 2, 1),
    ],
)
def test_main_source_id_integrity_failure(
    mocked_pipeline,
    counts,
):

    connection, regular, named = mocked_pipeline

    regular.fetchone.side_effect = [
        (
            verifier.INTEGRATION_DATABASE,
            "on",
            "repeatable read",
        ),
        counts,
    ]

    with pytest.raises(
        ValueError,
        match="Database source ID integrity failed",
    ):

        verifier.main()

    named.execute.assert_not_called()


def test_main_reconciliation_failure(
    mocked_pipeline,
    sample_record,
):

    connection, regular, named = mocked_pipeline

    named.__iter__.return_value = [
        change_field(
            sample_record,
            "Quantity",
            99,
        )
    ]

    with pytest.raises(
        ValueError,
        match="Independent reconciliation failed",
    ):

        verifier.main()


def test_main_expected_row_count_failure(
    mocked_pipeline,
    monkeypatch,
):

    monkeypatch.setattr(
        verifier,
        "EXPECTED_ROWS",
        2,
    )

    with pytest.raises(
        ValueError,
        match="Independent reconciliation failed",
    ):

        verifier.main()


def test_main_database_count_mismatch(
    mocked_pipeline,
):

    connection, regular, named = mocked_pipeline

    regular.fetchone.side_effect = [
        (
            verifier.INTEGRATION_DATABASE,
            "on",
            "repeatable read",
        ),
        (2, 2, 2),
    ]

    with pytest.raises(
        ValueError,
        match="Independent reconciliation failed",
    ):

        verifier.main()
