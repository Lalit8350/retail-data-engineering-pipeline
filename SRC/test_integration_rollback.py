
import os

import psycopg

from SRC import load_data as loader


# ==================================================
# 1. SAFETY CONFIGURATION
# ==================================================

INTEGRATION_DATABASE = "retail_analytics_integration"

EXPECTED_RECORDS = 536_643

UPDATE_ID = "SRC000001"

INSERT_ID = "SRC536644"


# ==================================================
# 2. TRANSACTIONAL ROLLBACK TEST
# ==================================================

def main():

    if os.getenv("PIPELINE_DB_NAME") != INTEGRATION_DATABASE:

        raise RuntimeError(
            "Safety stop: integration database required."
        )

    print("===== TRANSACTIONAL ROLLBACK TEST =====")

    failure_detected = False

    writes_verified = False

    try:

        with loader.get_connection() as conn:

            with conn.cursor() as cur:

                # Verify database identity.

                cur.execute("""
                    SELECT current_database();
                """)

                database = cur.fetchone()[0]

                if database != INTEGRATION_DATABASE:

                    raise RuntimeError(
                        "Incorrect target database."
                    )

                print(f"Database: {database}")

                # Prevent concurrent table writes.

                cur.execute("""
                    LOCK TABLE public.retail_transactions
                    IN SHARE ROW EXCLUSIVE MODE;
                """)

                # Validate original record count.

                cur.execute("""
                    SELECT COUNT(*)
                    FROM public.retail_transactions;
                """)

                original_count = cur.fetchone()[0]

                assert original_count == EXPECTED_RECORDS

                print(
                    f"Original records: {original_count:,}"
                )

                # Validate the existing record.

                cur.execute("""
                    SELECT
                        transaction_id,
                        quantity
                    FROM public.retail_transactions
                    WHERE source_record_id = %s;
                """, (UPDATE_ID,))

                assert cur.fetchone() == (1, 10)

                # Confirm new ID does not exist.

                cur.execute("""
                    SELECT COUNT(*)
                    FROM public.retail_transactions
                    WHERE source_record_id = %s;
                """, (INSERT_ID,))

                assert cur.fetchone()[0] == 0

                # ----------------------------------
                # Perform a real database update.
                # ----------------------------------

                cur.execute("""
                    UPDATE public.retail_transactions
                    SET
                        quantity = 99,
                        line_amount = 99 * unit_price
                    WHERE source_record_id = %s;
                """, (UPDATE_ID,))

                assert cur.rowcount == 1

                print("Uncommitted update: SUCCESS")

                # ----------------------------------
                # Perform a real database insert.
                # ----------------------------------

                cur.execute("""
                    INSERT INTO public.retail_transactions (
                        source_record_id,
                        invoice_no,
                        stock_code,
                        description,
                        quantity,
                        invoice_date,
                        unit_price,
                        customer_id,
                        country,
                        is_cancellation,
                        has_missing_customer_id,
                        has_missing_description,
                        has_non_positive_quantity,
                        has_non_positive_unit_price,
                        line_amount
                    )
                    VALUES (
                        %s,
                        '990003',
                        'ROLLBACK001',
                        'Synthetic Rollback Test',
                        5,
                        '2011-12-10 10:00:00',
                        10.0000,
                        99993,
                        'United Kingdom',
                        FALSE,
                        FALSE,
                        FALSE,
                        FALSE,
                        FALSE,
                        50.0000
                    );
                """, (INSERT_ID,))

                assert cur.rowcount == 1

                print("Uncommitted insert: SUCCESS")

                # ----------------------------------
                # Verify both uncommitted changes.
                # ----------------------------------

                cur.execute("""
                    SELECT quantity
                    FROM public.retail_transactions
                    WHERE source_record_id = %s;
                """, (UPDATE_ID,))

                assert cur.fetchone()[0] == 99

                cur.execute("""
                    SELECT COUNT(*)
                    FROM public.retail_transactions
                    WHERE source_record_id = %s;
                """, (INSERT_ID,))

                assert cur.fetchone()[0] == 1

                cur.execute("""
                    SELECT COUNT(*)
                    FROM public.retail_transactions;
                """)

                temporary_count = cur.fetchone()[0]

                assert temporary_count == EXPECTED_RECORDS + 1

                print(
                    f"Uncommitted records: "
                    f"{temporary_count:,}"
                )

                writes_verified = True

                # ----------------------------------
                # Deliberately violate UNIQUE.
                # ----------------------------------

                print(
                    "Triggering deliberate "
                    "unique constraint violation..."
                )

                cur.execute("""
                    INSERT INTO public.retail_transactions (
                        source_record_id
                    )
                    VALUES (%s);
                """, (INSERT_ID,))

                # If the expected constraint failure
                # does not occur, prevent a commit.

                raise RuntimeError(
                    "Expected constraint violation "
                    "did not occur."
                )

    except psycopg.errors.UniqueViolation as error:

        if not writes_verified:

            raise

        failure_detected = True

        print("Expected database failure detected.")

        print(f"SQLSTATE: {error.sqlstate}")

        print("Transaction context exited with an exception.")

    assert failure_detected

    # ==================================================
    # 3. VERIFY ROLLBACK USING A NEW CONNECTION
    # ==================================================

    with loader.get_connection() as conn:

        conn.read_only = True

        with conn.cursor() as cur:

            cur.execute("""
                SELECT
                    current_database(),
                    current_setting('transaction_read_only');
            """)

            assert cur.fetchone() == (
                INTEGRATION_DATABASE,
                "on",
            )

            cur.execute("""
                SELECT COUNT(*)
                FROM public.retail_transactions;
            """)

            final_count = cur.fetchone()[0]

            assert final_count == EXPECTED_RECORDS

            cur.execute("""
                SELECT
                    transaction_id,
                    quantity,
                    line_amount
                FROM public.retail_transactions
                WHERE source_record_id = %s;
            """, (UPDATE_ID,))

            from decimal import Decimal

            assert cur.fetchone() == (
                1,
                10,
                Decimal("25.5000"),
            )

            cur.execute("""
                SELECT COUNT(*)
                FROM public.retail_transactions
                WHERE source_record_id = %s;
            """, (INSERT_ID,))

            assert cur.fetchone()[0] == 0

    print("\n===== ROLLBACK RESULTS =====")

    print("Database failure detected: PASS")

    print("Uncommitted update reversed: PASS")

    print("Uncommitted insert reversed: PASS")

    print("Original transaction ID preserved: PASS")

    print(f"Final records: {final_count:,}")

    print("\nTRANSACTIONAL ROLLBACK PASSED.")


if __name__ == "__main__":

    main()
