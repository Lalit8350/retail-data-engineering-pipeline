
from decimal import Decimal
from unittest.mock import MagicMock

import psycopg
import pytest

from SRC import test_integration_rollback as rollback


# ==================================================
# 1. SAFE MOCKED DATABASE ENVIRONMENT
# ==================================================

@pytest.fixture(autouse=True)
def safe_environment(monkeypatch):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        rollback.INTEGRATION_DATABASE,
    )

    real_connect = MagicMock(
        side_effect=AssertionError(
            "Real database connections are prohibited."
        )
    )

    monkeypatch.setattr(
        rollback.psycopg,
        "connect",
        real_connect,
    )

    get_connection = MagicMock(
        side_effect=AssertionError(
            "Unexpected database connection."
        )
    )

    monkeypatch.setattr(
        rollback.loader,
        "get_connection",
        get_connection,
    )

    yield get_connection

    real_connect.assert_not_called()


# ==================================================
# 2. MOCKED TRANSACTION FIXTURE
# ==================================================

@pytest.fixture
def transaction(safe_environment):

    write_connection = MagicMock()

    write_connection.__enter__.return_value = (
        write_connection
    )

    write_cursor = MagicMock()

    write_connection.cursor.return_value.__enter__.return_value = (
        write_cursor
    )

    write_cursor.rowcount = 1

    write_cursor.fetchone.side_effect = [
        (rollback.INTEGRATION_DATABASE,),
        (rollback.EXPECTED_RECORDS,),
        (1, 10),
        (0,),
        (99,),
        (1,),
        (rollback.EXPECTED_RECORDS + 1,),
    ]

    def execute(sql, params=None):

        normalized = " ".join(sql.split())

        if (
            normalized.startswith("INSERT INTO")
            and "( source_record_id ) VALUES" in normalized
        ):

            raise psycopg.errors.UniqueViolation(
                "Deliberate duplicate source ID"
            )

    write_cursor.execute.side_effect = execute

    read_connection = MagicMock()

    read_connection.__enter__.return_value = (
        read_connection
    )

    read_cursor = MagicMock()

    read_connection.cursor.return_value.__enter__.return_value = (
        read_cursor
    )

    read_cursor.fetchone.side_effect = [
        (rollback.INTEGRATION_DATABASE, "on"),
        (rollback.EXPECTED_RECORDS,),
        (1, 10, Decimal("25.5000")),
        (0,),
    ]

    safe_environment.side_effect = [
        write_connection,
        read_connection,
    ]

    return (
        write_connection,
        write_cursor,
        read_connection,
        read_cursor,
    )


# ==================================================
# 3. DATABASE SAFETY
# ==================================================

@pytest.mark.parametrize(
    "database",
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
    database,
    monkeypatch,
    safe_environment,
):

    if database is None:

        monkeypatch.delenv(
            "PIPELINE_DB_NAME",
            raising=False,
        )

    else:

        monkeypatch.setenv(
            "PIPELINE_DB_NAME",
            database,
        )

    with pytest.raises(
        RuntimeError,
        match="Safety stop",
    ):

        rollback.main()

    safe_environment.assert_not_called()


def test_wrong_connected_database(
    transaction,
    safe_environment,
):

    _, write_cursor, _, _ = transaction

    write_cursor.fetchone.side_effect = [
        ("retail_analytics",),
    ]

    with pytest.raises(
        RuntimeError,
        match="Incorrect target database",
    ):

        rollback.main()

    assert safe_environment.call_count == 1


# ==================================================
# 4. SUCCESSFUL ROLLBACK CONTROL FLOW
# ==================================================

def test_successful_rollback(
    transaction,
    safe_environment,
    capsys,
):

    (
        write_connection,
        write_cursor,
        read_connection,
        read_cursor,
    ) = transaction

    rollback.main()

    captured = capsys.readouterr().out

    assert "TRANSACTIONAL ROLLBACK PASSED." in captured

    assert "Uncommitted update reversed: PASS" in captured

    assert "Uncommitted insert reversed: PASS" in captured

    assert "Original transaction ID preserved: PASS" in captured

    assert safe_environment.call_count == 2

    assert read_connection.read_only is True

    exception_type = (
        write_connection.__exit__.call_args.args[0]
    )

    assert exception_type is psycopg.errors.UniqueViolation


def test_expected_constraint_failure_does_not_occur(
    transaction,
    safe_environment,
):

    (
        write_connection,
        write_cursor,
        _,
        _,
    ) = transaction

    write_cursor.execute.side_effect = None

    with pytest.raises(
        RuntimeError,
        match="Expected constraint violation",
    ):

        rollback.main()

    assert safe_environment.call_count == 1

    assert (
        write_connection.__exit__.call_args.args[0]
        is RuntimeError
    )


def test_premature_unique_violation(
    transaction,
    safe_environment,
):

    _, write_cursor, _, _ = transaction

    write_cursor.execute.side_effect = (
        psycopg.errors.UniqueViolation(
            "Unexpected early failure"
        )
    )

    with pytest.raises(
        psycopg.errors.UniqueViolation,
    ):

        rollback.main()

    assert safe_environment.call_count == 1


# ==================================================
# 5. ORIGINAL AND UNCOMMITTED STATE VALIDATION
# ==================================================

@pytest.mark.parametrize(
    "index, invalid_result",
    [
        (1, (536642,)),
        (2, (2, 10)),
        (2, (1, 99)),
        (3, (1,)),
        (4, (10,)),
        (5, (0,)),
        (6, (536643,)),
    ],
)
def test_invalid_transaction_state(
    transaction,
    safe_environment,
    index,
    invalid_result,
):

    _, write_cursor, _, _ = transaction

    results = [
        (rollback.INTEGRATION_DATABASE,),
        (rollback.EXPECTED_RECORDS,),
        (1, 10),
        (0,),
        (99,),
        (1,),
        (rollback.EXPECTED_RECORDS + 1,),
    ]

    results[index] = invalid_result

    write_cursor.fetchone.side_effect = results

    with pytest.raises(AssertionError):

        rollback.main()

    assert safe_environment.call_count == 1


def test_update_rowcount_failure(
    transaction,
    safe_environment,
):

    _, write_cursor, _, _ = transaction

    write_cursor.rowcount = 0

    with pytest.raises(AssertionError):

        rollback.main()

    assert safe_environment.call_count == 1


# ==================================================
# 6. POST-ROLLBACK VERIFICATION
# ==================================================

@pytest.mark.parametrize(
    "index, invalid_result",
    [
        (0, ("retail_analytics", "on")),
        (0, (rollback.INTEGRATION_DATABASE, "off")),
        (1, (536644,)),
        (2, (2, 10, Decimal("25.5000"))),
        (2, (1, 99, Decimal("252.4500"))),
        (2, (1, 10, Decimal("99.0000"))),
        (3, (1,)),
    ],
)
def test_rollback_verification_failure(
    transaction,
    safe_environment,
    index,
    invalid_result,
):

    _, _, _, read_cursor = transaction

    results = [
        (rollback.INTEGRATION_DATABASE, "on"),
        (rollback.EXPECTED_RECORDS,),
        (1, 10, Decimal("25.5000")),
        (0,),
    ]

    results[index] = invalid_result

    read_cursor.fetchone.side_effect = results

    with pytest.raises(AssertionError):

        rollback.main()

    assert safe_environment.call_count == 2
