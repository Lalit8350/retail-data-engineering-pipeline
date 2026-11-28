
import hashlib
import json

from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock, PropertyMock

import pytest

from SRC import fingerprint_integration as fingerprint


# ==================================================
# 1. SAFE TEST ENVIRONMENT
# ==================================================

@pytest.fixture(autouse=True)
def safe_environment(monkeypatch):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        fingerprint.INTEGRATION_DATABASE,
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
        fingerprint.psycopg,
        "connect",
        connect,
    )

    return connect


# ==================================================
# 2. SAMPLE DATABASE RECORDS
# ==================================================

@pytest.fixture
def sample_record():

    return (
        1,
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


def change_field(record, index, value):

    modified = list(record)

    modified[index] = value

    return tuple(modified)


def second_record(record):

    modified = change_field(record, 0, 2)

    return change_field(
        modified,
        1,
        "SRC000002",
    )


# ==================================================
# 3. DATABASE CONNECTION SAFETY
# ==================================================

def test_valid_connection(safe_environment):

    connection = MagicMock()

    connection.info.dbname = (
        fingerprint.INTEGRATION_DATABASE
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    result = fingerprint.get_connection()

    assert result is connection

    assert connection.read_only is True

    assert connection.isolation_level == (
        fingerprint.psycopg.IsolationLevel.REPEATABLE_READ
    )

    safe_environment.assert_called_once_with(
        host="mock-host",
        port="5432",
        dbname=fingerprint.INTEGRATION_DATABASE,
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

        fingerprint.get_connection()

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

        fingerprint.get_connection()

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
        fingerprint.INTEGRATION_DATABASE
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    fingerprint.get_connection()

    assert (
        safe_environment.call_args.kwargs["port"]
        == "5432"
    )


def test_connected_database_mismatch(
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

        fingerprint.get_connection()

    connection.close.assert_called_once()


@pytest.mark.parametrize(
    "property_name",
    [
        "read_only",
        "isolation_level",
    ],
)
def test_connection_configuration_failure(
    safe_environment,
    property_name,
):

    connection = MagicMock()

    connection.info.dbname = (
        fingerprint.INTEGRATION_DATABASE
    )

    setattr(
        type(connection),
        property_name,
        PropertyMock(
            side_effect=RuntimeError(
                "Configuration failed"
            )
        ),
    )

    safe_environment.side_effect = None
    safe_environment.return_value = connection

    with pytest.raises(
        RuntimeError,
        match="Configuration failed",
    ):

        fingerprint.get_connection()

    connection.close.assert_called_once()


# ==================================================
# 4. MOCKED DATABASE FINGERPRINT WORKFLOW
# ==================================================

@pytest.fixture
def mocked_database(
    monkeypatch,
    sample_record,
):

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

    regular_cursor.fetchone.return_value = (
        fingerprint.INTEGRATION_DATABASE,
        "on",
        "repeatable read",
    )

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
        fingerprint,
        "get_connection",
        MagicMock(return_value=connection),
    )

    return (
        connection,
        regular_cursor,
        named_cursor,
    )


# ==================================================
# 5. FINGERPRINT OUTPUT VALIDATION
# ==================================================

def test_fingerprint_metadata(mocked_database):

    result = fingerprint.generate_fingerprint()

    assert result["database"] == (
        fingerprint.INTEGRATION_DATABASE
    )

    assert result["records"] == 1
    assert result["columns"] == 16
    assert result["read_only"] == "on"

    assert len(result["sha256"]) == 64

    assert all(
        character in "0123456789abcdef"
        for character in result["sha256"]
    )

    assert result["elapsed_seconds"] >= 0


def test_expected_sha256(
    mocked_database,
    sample_record,
):

    serialized = json.dumps(
        sample_record,
        default=str,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    expected = hashlib.sha256(
        (serialized + "\n").encode("utf-8")
    ).hexdigest()

    result = fingerprint.generate_fingerprint()

    assert result["sha256"] == expected


def test_identical_records_same_fingerprint(
    mocked_database,
):

    first = fingerprint.generate_fingerprint()

    second = fingerprint.generate_fingerprint()

    assert first["sha256"] == second["sha256"]

    assert first["records"] == second["records"]


def test_empty_database_fingerprint(
    mocked_database,
):

    connection, regular, named = mocked_database

    named.__iter__.return_value = []

    result = fingerprint.generate_fingerprint()

    assert result["records"] == 0

    assert result["sha256"] == (
        hashlib.sha256(b"").hexdigest()
    )


def test_multiple_database_records(
    mocked_database,
    sample_record,
):

    connection, regular, named = mocked_database

    named.__iter__.return_value = [
        sample_record,
        second_record(sample_record),
    ]

    result = fingerprint.generate_fingerprint()

    assert result["records"] == 2
    assert result["columns"] == 16


# ==================================================
# 6. DATA CHANGE DETECTION
# ==================================================

@pytest.mark.parametrize(
    "index, value",
    [
        (0, 999),
        (1, "SRC000099"),
        (2, "99999"),
        (3, "B002"),
        (4, "Modified description"),
        (5, 99),
        (6, datetime(2011, 2, 1, 10, 0, 0)),
        (7, Decimal("11.0000")),
        (8, 99999),
        (9, "France"),
        (10, True),
        (11, True),
        (12, True),
        (13, True),
        (14, True),
        (15, Decimal("99.0000")),
    ],
)
def test_changed_field_changes_fingerprint(
    mocked_database,
    sample_record,
    index,
    value,
):

    connection, regular, named = mocked_database

    before = fingerprint.generate_fingerprint()

    modified = change_field(
        sample_record,
        index,
        value,
    )

    named.__iter__.return_value = [
        modified
    ]

    after = fingerprint.generate_fingerprint()

    assert before["records"] == after["records"]

    assert before["sha256"] != after["sha256"]


def test_inserted_record_changes_fingerprint(
    mocked_database,
    sample_record,
):

    connection, regular, named = mocked_database

    before = fingerprint.generate_fingerprint()

    named.__iter__.return_value = [
        sample_record,
        second_record(sample_record),
    ]

    after = fingerprint.generate_fingerprint()

    assert before["records"] == 1
    assert after["records"] == 2

    assert before["sha256"] != after["sha256"]


def test_deleted_record_changes_fingerprint(
    mocked_database,
    sample_record,
):

    connection, regular, named = mocked_database

    named.__iter__.return_value = [
        sample_record,
        second_record(sample_record),
    ]

    before = fingerprint.generate_fingerprint()

    named.__iter__.return_value = [
        sample_record
    ]

    after = fingerprint.generate_fingerprint()

    assert before["records"] == 2
    assert after["records"] == 1

    assert before["sha256"] != after["sha256"]


def test_restored_record_same_fingerprint(
    mocked_database,
    sample_record,
):

    connection, regular, named = mocked_database

    original = fingerprint.generate_fingerprint()

    named.__iter__.return_value = [
        change_field(
            sample_record,
            5,
            99,
        )
    ]

    modified = fingerprint.generate_fingerprint()

    named.__iter__.return_value = [
        sample_record
    ]

    restored = fingerprint.generate_fingerprint()

    assert original["sha256"] != modified["sha256"]

    assert original["sha256"] == restored["sha256"]


def test_record_order_affects_fingerprint(
    mocked_database,
    sample_record,
):

    connection, regular, named = mocked_database

    second = second_record(sample_record)

    named.__iter__.return_value = [
        sample_record,
        second,
    ]

    first = fingerprint.generate_fingerprint()

    named.__iter__.return_value = [
        second,
        sample_record,
    ]

    reordered = fingerprint.generate_fingerprint()

    assert first["sha256"] != reordered["sha256"]


# ==================================================
# 7. SERIALIZATION EDGE CASES
# ==================================================

@pytest.mark.parametrize(
    "index, value",
    [
        (4, None),
        (8, None),
        (4, ""),
        (4, "Café — 日本語"),
        (4, 'Product "A"'),
        (4, "First line\nSecond line"),
        (4, "Product, with comma"),
        (5, -5),
        (7, Decimal("0.0000")),
        (15, Decimal("-50.0000")),
    ],
)
def test_serialization_edge_cases(
    mocked_database,
    sample_record,
    index,
    value,
):

    connection, regular, named = mocked_database

    modified = change_field(
        sample_record,
        index,
        value,
    )

    named.__iter__.return_value = [
        modified
    ]

    serialized = json.dumps(
        modified,
        default=str,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    expected = hashlib.sha256(
        (serialized + "\n").encode("utf-8")
    ).hexdigest()

    result = fingerprint.generate_fingerprint()

    assert result["records"] == 1
    assert result["sha256"] == expected


# ==================================================
# 8. TRANSACTION AND CURSOR SAFETY
# ==================================================

@pytest.mark.parametrize(
    "database, read_only, isolation",
    [
        (
            "retail_analytics",
            "on",
            "repeatable read",
        ),
        (
            fingerprint.INTEGRATION_DATABASE,
            "off",
            "repeatable read",
        ),
        (
            fingerprint.INTEGRATION_DATABASE,
            "on",
            "read committed",
        ),
    ],
)
def test_database_safety_failure(
    mocked_database,
    database,
    read_only,
    isolation,
):

    connection, regular, named = mocked_database

    regular.fetchone.return_value = (
        database,
        read_only,
        isolation,
    )

    with pytest.raises(
        RuntimeError,
        match="Database safety validation failed",
    ):

        fingerprint.generate_fingerprint()

    named.execute.assert_not_called()


def test_server_side_cursor_configuration(
    mocked_database,
):

    connection, regular, named = mocked_database

    fingerprint.generate_fingerprint()

    connection.cursor.assert_any_call(
        name="fingerprint_cursor"
    )

    assert named.itersize == fingerprint.FETCH_SIZE


def test_deterministic_sql_ordering(
    mocked_database,
):

    connection, regular, named = mocked_database

    fingerprint.generate_fingerprint()

    sql = named.execute.call_args.args[0]

    assert (
        'ORDER BY source_record_id COLLATE "C"'
        in sql
    )

    assert "FROM public.retail_transactions" in sql


def test_all_database_columns_selected(
    mocked_database,
):

    connection, regular, named = mocked_database

    fingerprint.generate_fingerprint()

    sql = named.execute.call_args.args[0]

    selected = (
        sql.split("SELECT", 1)[1]
        .split("FROM", 1)[0]
    )

    columns = [
        column.strip()
        for column in selected.split(",")
    ]

    assert columns == [
        "transaction_id",
        "source_record_id",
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


def test_database_query_failure(
    mocked_database,
):

    connection, regular, named = mocked_database

    named.execute.side_effect = RuntimeError(
        "Database query failed"
    )

    with pytest.raises(
        RuntimeError,
        match="Database query failed",
    ):

        fingerprint.generate_fingerprint()

    assert (
        connection.__exit__.call_args.args[0]
        is RuntimeError
    )
