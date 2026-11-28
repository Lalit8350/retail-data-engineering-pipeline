# Retail Data Engineering Pipeline

## Project Overview

This project implements a retail data engineering pipeline using Python, pandas, PostgreSQL and SQL. It demonstrates real-world data ingestion, transformation, data-quality validation, bulk database loading, incremental processing, idempotency, transaction management, pipeline orchestration and independent source-to-target reconciliation.

The pipeline processes 541,909 raw retail transaction records and has been successfully integration-tested using 536,641 cleaned records in an isolated PostgreSQL database.

The project focuses on reliable, reproducible and validated data engineering workflows.

## Project Highlights

| Metric | Verified Result |
|---|---:|
| Raw dataset records | 541,909 |
| Exact duplicates removed | 5,268 |
| Cleaned and loaded records | 536,641 |
| Unique source identifiers | 536,641 |
| Initial full-dataset load | 29.18 seconds |
| Initial loading throughput | 18,391.96 records/second |
| Idempotent full-dataset reload | 22.27 seconds |
| Independent field comparisons | 7,512,974 |
| Reconciliation mismatches | 0 |
| Automated tests passed | 459 |
| Overall statement coverage | 72.39% |
| Core component coverage | 95–99% |

Performance measurements were obtained in the local development environment on November 28, 2026.

## Key Features

- Real-world retail dataset ingestion.
- Data cleaning and exact duplicate removal.
- Persistent source record identifiers for a fixed dataset.
- Source manifest creation and validation.
- Data-quality flag generation.
- Strict CSV schema and data-type validation.
- PostgreSQL bulk loading using COPY.
- Temporary staging tables.
- Incremental loading using UPSERT.
- Inserted, updated and unchanged-record classification.
- Idempotent full-dataset loading.
- SHA-256 database fingerprint verification.
- Transactional rollback testing.
- Explicit database and input-path safety restrictions.
- Independent streaming source-to-target reconciliation.
- Read-only, repeatable-read database verification.
- Python pipeline orchestration.
- Timestamped logging and performance measurement.
- Automated unit and dataset regression testing.
- Pinned direct Python dependencies.

## Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.14.4 | Pipeline development |
| pandas | Data processing and transformation |
| NumPy | Numerical validation |
| PostgreSQL 18.6 | Relational data storage |
| SQL | Database operations and analytical queries |
| Psycopg 3 | Python-to-PostgreSQL connectivity |
| python-dotenv | Environment configuration |
| openpyxl | Excel data ingestion |
| hashlib | SHA-256 fingerprint generation |
| Pytest | Automated testing |
| pytest-cov | Statement coverage measurement |
| Git and GitHub | Version control |
| Ubuntu WSL | Development and execution environment |

## Dataset

The project uses the UCI Online Retail dataset, containing transactions from a UK-based online retailer between December 2010 and December 2011.

Source:

https://archive.ics.uci.edu/dataset/352/online+retail

### Dataset Statistics

| Metric | Count |
|---|---:|
| Original records | 541,909 |
| Original columns | 8 |
| Exact duplicates removed | 5,268 |
| Cleaned records | 536,641 |
| Processed columns | 15 |
| Unique source identifiers | 536,641 |

### Original Dataset Columns

- InvoiceNo
- StockCode
- Description
- Quantity
- InvoiceDate
- UnitPrice
- CustomerID
- Country

## Project Architecture

The project currently supports two related but separate execution paths.

### Full-Dataset Integration Pipeline

```text
Raw Online Retail Dataset
          |
          v
Source Data Inspection
          |
          v
Cleaning and Deduplication
          |
          v
Source Manifest Validation
          |
          v
Source Record ID Assignment
          |
          v
Data-Quality Flag Generation
          |
          v
Cleaned Retail CSV
          |
          v
Strict Input Validation
          |
          v
PostgreSQL COPY
          |
          v
Temporary Staging Table
          |
          v
Incremental UPSERT
          |
          v
Integration Database
          |
          v
Independent Streaming Reconciliation
          |
          v
SHA-256 Fingerprint Verification
```

The complete cleaned dataset has been successfully loaded into an isolated integration database.

Full-dataset loading, reconciliation and fingerprint generation are currently executed through separate Python commands.

### Automated Synthetic Test Pipeline

```text
Python Pipeline Orchestrator
          |
          v
Stage 1: Full-Dataset Cleaning
          |
          v
Stage 2: Synthetic CSV Loading
          |
          v
PostgreSQL COPY and UPSERT
          |
          v
Synthetic Test Database
          |
          v
Stage 3: Independent Verification
          |
          v
Pipeline Status and Execution Logs
```

The orchestrator performs full-dataset cleaning followed by loading and reconciliation of a separate synthetic dataset.

The synthetic CSV is not generated from the cleaned full dataset during orchestration.

The current orchestrator does not automatically load the complete dataset into the integration database.

## Project Structure

```text
retail-data-engineering-pipeline/
|
|-- SRC/
|   |-- inspect_data.py
|   |-- clean_data.py
|   |-- backfill_source_ids.py
|   |-- verify_source_ids.py
|   |-- create_test_data.py
|   |-- create_integration_batch.py
|   |-- load_data.py
|   |-- run_pipeline.py
|   |-- verify_test_load.py
|   |-- verify_integration_load.py
|   |-- fingerprint_integration.py
|   `-- test_integration_rollback.py
|
|-- SQL/
|   `-- retail_analysis.sql
|
|-- Tests/
|   |-- test_clean_data.py
|   |-- test_load_data.py
|   |-- test_run_pipeline.py
|   |-- test_verify_test_load.py
|   |-- test_loader_integration_safety.py
|   |-- test_verify_integration_load.py
|   |-- test_fingerprint_integration.py
|   |-- test_create_integration_batch.py
|   |-- test_loader_regression.py
|   `-- test_transactional_rollback.py
|
|-- data/                       # Local, Git-ignored
|   |-- raw/
|   |-- processed/
|   |-- metadata/
|   `-- test/
|
|-- logs/                       # Local, Git-ignored
|-- .env                        # Local, Git-ignored
|-- .gitignore
|-- .gitattributes
|-- pytest.ini
|-- requirements.txt
|-- requirements-dev.txt
|-- run_pipeline.sh
|-- table_schema.txt
`-- README.md
```

## Pipeline Components

| Component | Responsibility |
|---|---|
| inspect_data.py | Inspect source data and identify quality issues |
| clean_data.py | Clean, transform and validate retail records |
| backfill_source_ids.py | Historical source ID and manifest backfill |
| verify_source_ids.py | Verify existing analytical database records |
| create_test_data.py | Generate synthetic test data |
| create_integration_batch.py | Generate controlled incremental integration fixtures |
| load_data.py | Validate and incrementally load PostgreSQL records |
| run_pipeline.py | Coordinate synthetic pipeline stages |
| verify_test_load.py | Independently reconcile synthetic records |
| verify_integration_load.py | Stream and reconcile the complete integration dataset |
| fingerprint_integration.py | Generate a SHA-256 fingerprint of stored records |
| test_integration_rollback.py | Validate real PostgreSQL transactional rollback |

## Data Cleaning and Transformation

The cleaning process includes:

1. Reading the original retail dataset.
2. Removing exact duplicate records.
3. Validating the source record manifest.
4. Assigning source record identifiers.
5. Standardizing text fields.
6. Converting customer IDs to nullable integers.
7. Generating cancellation and data-quality flags.
8. Calculating transaction line amounts.
9. Exporting the processed dataset.
10. Validating the resulting CSV.

The transaction line amount is calculated as:

```text
LineAmount = Quantity * UnitPrice
```

Potentially problematic business records are flagged rather than automatically deleted.

### Data-Quality Findings

| Quality condition | Records |
|---|---:|
| Cancellation records | 9,251 |
| Missing customer IDs | 135,037 |
| Missing descriptions | 1,455 |
| Non-positive quantities | 10,587 |
| Non-positive unit prices | 2,512 |

These conditions can overlap. Their counts should not be added together to calculate a total number of affected records.

## Source Record Identification

Each retained record is assigned a source record identifier.

```text
SRC000001
SRC000002
SRC000003
...
SRC536641
```

A local source manifest stores:

- Retained row number.
- Source record identifier.

The manifest is validated for:

- Expected record count.
- Required columns.
- Missing identifiers.
- Blank identifiers.
- Duplicate identifiers.
- Sequential retained row numbers.
- Consistency with the cleaned dataset.

The synthetic test dataset uses a separate TEST identifier namespace.

The source identifiers are positional and designed for the fixed source dataset. They are not a general-purpose identity strategy for arbitrarily reordered or changing source files.

## PostgreSQL Database Design

The project uses three separate PostgreSQL databases.

| Database | Purpose |
|---|---|
| retail_analytics | Existing analytical database containing the full dataset |
| retail_analytics_test | Isolated synthetic loading and reconciliation |
| retail_analytics_integration | Isolated full-dataset integration testing |

The incremental loader permits only:

- retail_analytics_test
- retail_analytics_integration

Loading into the existing retail_analytics database is intentionally disabled.

### Integration Table Schema

The integration database contains the public.retail_transactions table.

```sql
CREATE TABLE public.retail_transactions (
    invoice_no VARCHAR(20),
    stock_code VARCHAR(30),
    description TEXT,
    quantity INTEGER,
    invoice_date TIMESTAMP WITHOUT TIME ZONE,
    unit_price NUMERIC(12,4),
    customer_id BIGINT,
    country TEXT,
    is_cancellation BOOLEAN,
    has_missing_customer_id BOOLEAN,
    has_missing_description BOOLEAN,
    has_non_positive_quantity BOOLEAN,
    has_non_positive_unit_price BOOLEAN,
    line_amount NUMERIC(18,4),
    transaction_id BIGINT
        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_record_id VARCHAR(20) NOT NULL UNIQUE,
    CONSTRAINT source_record_id_not_blank
        CHECK (BTRIM(source_record_id) <> '')
);
```

This schema contains 14 business columns, a source record identifier and a database-generated transaction identity.

The source identifier supports incremental matching, while the transaction identity provides a database-generated primary key.

### Observed Integration Storage

| Metric | Observed size |
|---|---:|
| Database size | 116 MB |
| Table heap | 80 MB |
| Table indexes | 28 MB |
| Total table size | 108 MB |

These measurements were recorded following the initial full-dataset load. Storage consumption may change following subsequent database operations.

## Input Validation

The incremental loader validates records before opening the database connection for loading.

Validation includes:

- Explicit target database selection.
- Authorized CSV input paths.
- Required columns.
- Duplicate mapped column names.
- Non-empty datasets.
- Missing and blank source identifiers.
- Duplicate source identifiers.
- Database-specific source identifier namespaces.
- Expected full-dataset record count.
- Expected full-dataset source identifier range.
- Text field length restrictions.
- Customer ID format and integer range.
- PostgreSQL INTEGER quantity limits.
- Decimal precision and numeric range.
- Boolean flag values.
- Invoice timestamp parsing.

Malformed customer IDs are rejected rather than silently converted to missing values.

Small floating-point representation artifacts from the existing cleaning process are permitted within a defined decimal tolerance.

## Incremental Loading

The incremental loader uses PostgreSQL COPY to transfer validated records into a temporary staging table.

The loading process includes:

1. Validate the requested database and CSV path.
2. Read and validate source records.
3. Convert values to database-compatible types.
4. Verify the actual connected database.
5. Start a database transaction.
6. Acquire a table lock to coordinate concurrent writes.
7. Create a temporary staging table.
8. Transfer records using PostgreSQL COPY.
9. Validate staging counts and source identifiers.
10. Classify inserted, updated and unchanged records.
11. Execute incremental UPSERT.
12. Validate target integrity and staged-to-target values.
13. Commit or roll back the transaction.
14. Report execution time and processing throughput.

### UPSERT Behaviour

The loader uses PostgreSQL ON CONFLICT with source_record_id as the conflict key.

- New source identifiers are inserted.
- Existing records are updated only when business values differ.
- Unchanged records are skipped.
- Existing transaction identities are preserved.
- Historical records absent from an incoming batch are not automatically deleted.

NULL-safe comparisons use PostgreSQL IS DISTINCT FROM.

Final staged-to-target validation detects both missing target records and mismatched business values before committing.

## Synthetic Integration Test Results

The following behaviours were verified using a real isolated PostgreSQL test database.

| Scenario | Inserted | Updated | Skipped | Target records |
|---|---:|---:|---:|---:|
| Initial synthetic load | 3 | 0 | 0 | 3 |
| Incremental load | 1 | 1 | 2 | 4 |
| Idempotent rerun | 0 | 0 | 4 | 4 |

Invalid input rejection and rollback following a deliberately triggered database constraint violation were also verified.

## Full-Dataset Integration Testing

Full-dataset integration testing was completed using the retail_analytics_integration database.

### Initial Full-Dataset Load

| Metric | Result |
|---|---:|
| Source records | 536,641 |
| Inserted records | 536,641 |
| Updated records | 0 |
| Skipped records | 0 |
| Target records | 536,641 |
| CSV preparation | 3.98 seconds |
| COPY execution | 1.56 seconds |
| UPSERT execution | 15.47 seconds |
| Database transaction | 25.16 seconds |
| Total execution | 29.18 seconds |
| Processing throughput | 18,391.96 records/second |

### Full-Dataset Idempotency Test

The same complete source dataset was loaded again.

| Metric | Result |
|---|---:|
| Inserted records | 0 |
| Updated records | 0 |
| Skipped records | 536,641 |
| Target records | 536,641 |
| Total execution | 22.27 seconds |
| Processing throughput | 24,096.99 records/second |
| Database fingerprint | Unchanged |

The second load preserved all stored record values and transaction identities.

### Mixed Incremental Batch

A controlled five-record integration fixture was generated without modifying the original cleaned dataset.

The fixture contained:

- Two modified existing records.
- One unchanged existing record.
- Two new synthetic records.

| Scenario | Inserted | Updated | Skipped | Target records |
|---|---:|---:|---:|---:|
| Initial full load | 536,641 | 0 | 0 | 536,641 |
| Full-dataset rerun | 0 | 0 | 536,641 | 536,641 |
| Mixed incremental batch | 2 | 2 | 1 | 536,643 |
| Mixed batch rerun | 0 | 0 | 5 | 536,643 |
| Original dataset reload | 0 | 2 | 536,639 | 536,643 |

Following the original dataset reload, the two synthetic integration records were removed through a separately guarded restoration transaction.

The final integration database contained exactly 536,641 records.

Independent reconciliation and fingerprint comparison confirmed restoration of the original logical database contents.

## Transaction Management and Rollback

A real PostgreSQL rollback test was performed against the isolated integration database.

The test:

1. Verified the target database and expected starting state.
2. Started a database transaction.
3. Updated an existing record.
4. Inserted a new synthetic record.
5. Verified both uncommitted changes.
6. Deliberately triggered a unique constraint violation.
7. Allowed the failed transaction to roll back.
8. Opened a new database connection.
9. Verified that both changes were reversed.

### Rollback Results

| Validation | Result |
|---|---|
| Uncommitted update executed | PASS |
| Uncommitted insert executed | PASS |
| Expected unique constraint violation | PASS |
| SQLSTATE | 23505 |
| Update reversed | PASS |
| Insert reversed | PASS |
| Original transaction identity preserved | PASS |
| Database fingerprint preserved | PASS |

The rollback test demonstrates PostgreSQL transaction atomicity and connection-context transaction handling.

The real full-dataset rollback test uses direct SQL through the loader's connection function rather than invoking the complete loader main function.

PostgreSQL identity sequences may advance even when a transaction is rolled back. Logical record preservation does not imply sequence-state preservation.

The manual rollback script requires the specific mixed-batch database state containing 536,643 records. It must not be executed against the restored baseline without deliberately recreating its prerequisites.

## Independent Data Reconciliation

The project contains separate independent verifiers for synthetic and full-dataset integration records.

### Synthetic Reconciliation

The synthetic verifier compares the designated test CSV against the complete synthetic test table.

| Metric | Result |
|---|---:|
| Expected records | 4 |
| Actual records | 4 |
| Missing source IDs | 0 |
| Unexpected source IDs | 0 |
| Column value mismatches | 0 |

### Full-Dataset Streaming Reconciliation

The integration verifier independently reads the cleaned source CSV and streams database records through a server-side PostgreSQL cursor.

It uses:

- Python CSV streaming.
- Independent source-to-target column mapping.
- Ordered source record identifiers.
- A server-side database cursor.
- A fetch size of 10,000 records.
- Read-only database transactions.
- Repeatable-read transaction isolation.
- Sorted-stream merge reconciliation.
- Decimal comparison tolerance.
- Limited mismatch reporting.

The merge reconciliation avoids materializing the complete source and target datasets in Python memory.

The merge algorithm has O(N + M) time complexity for already ordered streams, excluding database query sorting costs.

### Final Reconciliation Results

| Metric | Result |
|---|---:|
| Source records | 536,641 |
| Database records | 536,641 |
| Matched source identifiers | 536,641 |
| Missing identifiers | 0 |
| Unexpected identifiers | 0 |
| Mismatched records | 0 |
| Field mismatches | 0 |
| Business columns per record | 14 |
| Total field comparisons | 7,512,974 |
| Verification time | 11.96 seconds |
| Verification throughput | 44,877.27 records/second |
| Transaction read-only | on |
| Transaction isolation | repeatable read |
| Exit code | 0 |

Independent reconciliation occurs after the loader commits its transaction.

It detects inconsistencies but does not automatically reverse an already committed load.

The full-dataset verifier expects the restored baseline dataset rather than an arbitrary target containing additional incremental records.

## Database Fingerprint Verification

A deterministic SHA-256 fingerprint is generated from ordered database records.

The fingerprint includes all 16 stored columns:

- Database-generated transaction identity.
- Source record identifier.
- All 14 business columns.

Records are streamed in source identifier order and serialized consistently before hashing.

The verified baseline fingerprint is:

```text
342d35e143b41527024e37a18418d9a6737be60f84e22a117c7a39e4dc3dca22
```

Fingerprint comparisons confirmed logical record preservation during:

- Full-dataset idempotent reloads.
- Mixed-batch idempotent reloads.
- Transactional rollback.
- Restoration of the original integration dataset.
- Synthetic orchestrator regression testing.

The fingerprint represents stored logical record values. It does not verify physical database pages, sequence state or all database metadata.

## Pipeline Orchestration

The Python orchestrator coordinates three sequential stages:

1. Full-dataset cleaning and validation.
2. PostgreSQL incremental loading of synthetic test records.
3. Independent synthetic database verification.

The orchestrator provides:

- Explicit synthetic database and CSV configuration.
- Stage execution ordering.
- Subprocess execution.
- Stage-level timing.
- Total pipeline execution timing.
- Failure propagation.
- Prevention of subsequent stage execution after failure.
- Final success or failure reporting.

### Latest Orchestrator Regression

| Metric | Result |
|---|---:|
| Completed stages | 3/3 |
| Incremental loading | 0.92 seconds |
| Independent verification | 0.90 seconds |
| Total execution time | 21.71 seconds |
| Synthetic records reconciled | 4 |
| Reconciliation mismatches | 0 |
| Integration database fingerprint | Unchanged |
| Final status | SUCCESS |

Full-dataset orchestration through Apache Airflow is planned for a subsequent milestone.

## Logging and Monitoring

The pipeline generates timestamped local logs.

| Log file | Purpose |
|---|---|
| logs/pipeline.log | Incremental loading and validation |
| logs/orchestrator.log | Stage execution and pipeline status |
| logs/verification.log | Synthetic reconciliation |
| logs/integration_verification.log | Full-dataset reconciliation |
| logs/milestone13_final_tests.log | Final automated regression results |
| logs/milestone13_final_reconciliation.log | Final integration verification results |

Logging includes execution times, record counts, inserted and updated records, skipped records, validation failures and processing throughput.

Local logs and fingerprint output files are excluded from Git version control.

## Installation

### Prerequisites

- Python 3.14.4 for the validated environment.
- PostgreSQL 18.6 for the validated database environment.
- Git.
- Ubuntu or Ubuntu WSL.

### Clone the Repository

```bash
git clone https://github.com/Lalit8350/retail-data-engineering-pipeline.git
cd retail-data-engineering-pipeline
```

### Create a Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Use a Python 3.14.4 interpreter when reproducing the validated environment.

### Install Runtime Dependencies

```bash
python -m pip install -r requirements.txt
```

### Install Development Dependencies

```bash
python -m pip install -r requirements-dev.txt
```

### Verify Dependency Compatibility

```bash
python -m pip check
```

Direct dependencies are pinned to versions used in the validated development environment.

Transitive dependencies are not fully locked.

## Environment Configuration

Database credentials must be configured locally in a .env file.

Example:

```dotenv
DB_HOST=your_database_host
DB_PORT=5432
DB_NAME=retail_analytics
DB_USER=your_database_user
DB_PASSWORD=your_database_password
```

Replace the placeholders with local database configuration.

DB_NAME is retained for historical project utilities.

The current incremental loader requires PIPELINE_DB_NAME to explicitly select an authorized database.

CSV_PATH selects the source CSV, subject to database-specific path restrictions.

Never commit database passwords or the .env file to GitHub.

## Running Automated Tests

### Run Isolated Automated Tests

The isolated tests are designed to run without the original retail dataset or a live PostgreSQL connection.

```bash
python -m pytest -m "not dataset" -q
```

Expected test selection:

```text
432 tests selected
27 dataset tests deselected
```

### Run Dataset-Dependent Tests

The cleaned CSV and source manifest must already exist locally.

```bash
python -m pytest -m dataset -q
```

Verified result:

```text
27 passed, 432 deselected
```

### Run the Complete Test Suite

```bash
python -m pytest -v
```

### Run Tests with Coverage

```bash
python -m pytest -q \
    --cov=SRC \
    --cov-report=term-missing \
    --cov-fail-under=72
```

The complete coverage run requires the locally generated dataset files.

## Automated Testing Results

Validated on November 28, 2026.

| Test category | Passing tests |
|---|---:|
| Dataset quality and source manifest | 27 |
| Pipeline orchestration | 13 |
| Incremental loader, safety and regression | 122 |
| Synthetic reconciliation | 41 |
| Full-dataset reconciliation | 101 |
| Fingerprint generation | 56 |
| Integration fixture generation | 73 |
| Transactional rollback | 26 |
| Total | 459 |

### Final Test Execution

| Metric | Result |
|---|---:|
| Passed tests | 459 |
| Failed tests | 0 |
| Execution time | 5.08 seconds |
| Covered statements | 839 |
| Total statements | 1,159 |
| Overall statement coverage | 72.39% |
| Required coverage threshold | 72% |
| Exit code | 0 |

### Core Component Statement Coverage

| Component | Coverage |
|---|---:|
| Transactional rollback utility | 99% |
| Incremental loader | 98% |
| Integration fixture generator | 98% |
| Full-dataset verifier | 97% |
| Synthetic verifier | 97% |
| Fingerprint generator | 96% |
| Pipeline orchestrator | 95% |
| Overall SRC directory | 72.39% |

The dataset-dependent tests validate generated data rather than directly executing the cleaning source code.

Database-related automated tests use mocks to validate application behaviour without requiring live database connections.

Mocked tests complement but do not replace real PostgreSQL integration testing.

Statement coverage measures executed source statements, not complete behavioural or branch coverage.

## Reproducibility Validation

During the previous testing milestone, the isolated test suite was successfully executed in a separate Python virtual environment.

An additional validation copied only source files, tests and dependency configuration into a temporary directory without:

- Local retail datasets.
- A local .env file.
- A live database connection.

All 79 isolated tests available at that milestone passed in the temporary environment.

The expanded test suite now contains 432 non-dataset tests and 27 dataset-dependent tests.

Complete fresh-machine database provisioning and full pipeline reproducibility are not yet automated.

## Running the Synthetic Test Pipeline

The orchestrator requires:

- The original local retail dataset.
- A valid source manifest.
- The synthetic test CSV.
- A configured PostgreSQL test database.
- Valid local database credentials.

Run:

```bash
python SRC/run_pipeline.py
```

The orchestrator explicitly selects retail_analytics_test and the synthetic test CSV.

The existing run_pipeline.sh is a legacy, machine-specific loader launcher. It is not the recommended entry point for the current three-stage orchestrator.

## Running Full-Dataset Integration

### Prerequisites

- A locally configured retail_analytics_integration database.
- The integration table schema documented above.
- Valid database credentials.
- The cleaned retail CSV.
- The validated source manifest.

Database creation and schema provisioning are currently manual.

### Execute Full-Dataset Loading

From the project root:

```bash
PIPELINE_DB_NAME=retail_analytics_integration \
CSV_PATH="$PWD/data/processed/retail_cleaned.csv" \
python SRC/load_data.py
```

The command writes only to the authorized integration database when its safety checks pass.

For an empty integration table, the expected initial load is 536,641 inserted records.

For the restored baseline table, the expected result is:

```text
Inserted: 0
Updated: 0
Skipped: 536,641
Total target records: 536,641
```

### Execute Independent Reconciliation

```bash
PIPELINE_DB_NAME=retail_analytics_integration \
python SRC/verify_integration_load.py
```

Expected result:

```text
Source records: 536,641
Database records: 536,641
Matched ids: 536,641
Missing ids: 0
Unexpected ids: 0
Mismatched records: 0
Field mismatches: 0
Field comparisons: 7,512,974

INDEPENDENT FULL-DATASET RECONCILIATION PASSED.
```

### Generate Database Fingerprint

```bash
PIPELINE_DB_NAME=retail_analytics_integration \
python SRC/fingerprint_integration.py
```

This operation is read-only.

### Generate an Incremental Integration Fixture

```bash
python SRC/create_integration_batch.py
```

The generated fixture is stored locally at:

```text
data/test/retail_integration_batch.csv
```

Fixture generation does not perform database writes.

Loading this fixture intentionally changes the integration database. It should only be performed as part of a controlled incremental testing and restoration procedure.

## SQL Analysis

PostgreSQL is used to analyse processed retail transaction data.

The SQL analysis includes:

1. Transaction amounts by country.
2. Monthly transaction summaries.
3. Top products by transaction amount.
4. Investigation of large manual cancellation records.
5. Top merchandise product by country using CTEs and window functions.

SQL queries are stored in:

```text
SQL/retail_analysis.sql
```

## Data Investigation Findings

### Cancellation Investigation

The product PAPER CRAFT, LITTLE BIRDIE had a transaction of 80,995 units worth GBP 168,469.60 and a corresponding cancellation of -80,995 units worth GBP -168,469.60.

The two records offset each other, producing a net quantity and net line amount of zero for those records.

### Manual Adjustments

The analysis identified 31 manual cancellation records with absolute line amounts greater than GBP 1,000.

Their combined absolute amount was GBP 106,760.41.

These records were flagged for further investigation rather than automatically classified as data errors.

## Database Safety

The project includes explicit safety restrictions:

- The incremental loader permits only the synthetic and integration databases.
- Production analytical database loading is disabled.
- The actual connected database is verified.
- Authorized CSV paths are enforced.
- Synthetic and integration source identifier namespaces are separated.
- Full-dataset row counts and identifier ranges are validated.
- Loading operations execute within a database transaction.
- Independent integration reconciliation uses read-only, repeatable-read transactions.
- Fingerprint generation uses read-only database access.
- Automated database unit tests use mocked connections.
- Database credentials, datasets and logs are excluded from Git.
- Integration database restoration is independently verified.

Historical backfill and verification utilities have separate purposes and do not necessarily implement the same safety restrictions.

Review their configuration and behaviour before executing them.

## Current Project Status

### Completed

- Source-data inspection.
- Data cleaning and transformation.
- Data-quality validation.
- Source identifier and manifest management.
- Full-dataset PostgreSQL storage.
- Analytical SQL queries.
- Synthetic incremental integration testing.
- Isolated full-dataset incremental loading.
- Strict input validation.
- Full-dataset performance benchmarking.
- Full-dataset idempotency testing.
- Mixed incremental batch testing.
- Real PostgreSQL transaction rollback testing.
- Streaming source-to-target reconciliation.
- SHA-256 database fingerprint verification.
- Integration database restoration.
- Python pipeline orchestration.
- Orchestrator isolation regression testing.
- Automated unit and dataset regression testing.
- Dependency management.
- Previous fresh-environment isolated test validation.

### Planned Improvements

- Apache Airflow orchestration.
- Full-dataset workflow automation.
- Docker containerization.
- Dimensional modelling and data warehousing.
- Cloud integration.
- GitHub Actions CI/CD.
- Automated database provisioning.
- Import-safe refactoring of data-cleaning components.
- Expanded source-code and integration test coverage.
- Improved architecture and deployment documentation.

## Current Limitations

- The current orchestrator loads synthetic records rather than automatically loading the complete retail dataset.
- Source identifiers depend on the fixed source dataset and its retained row order.
- The incremental loader materializes the validated dataset in memory.
- Full-dataset reconciliation expects the original baseline source and target state.
- Independent post-commit reconciliation does not automatically reverse committed changes.
- Duplicate mapped column names are validated, but duplicate raw CSV headers may be renamed by pandas before validation.
- Database constraints remain necessary for numeric range edge cases.
- Database fingerprints do not capture sequence state or physical database changes.
- Some historical utilities and data-processing modules have no measured statement coverage.
- Automated tests do not establish complete branch or behavioural coverage.
- Direct dependencies are pinned, but transitive dependencies are not fully locked.
- Database provisioning and complete fresh-machine pipeline setup are not automated.
- Performance benchmarks are local measurements rather than distributed or cloud scalability guarantees.
- Apache Airflow, Docker, cloud deployment and CI/CD are planned rather than implemented.

## Key Learning Outcomes

This project demonstrates practical experience with:

- Python-based ETL development.
- Data ingestion and transformation.
- Data-quality engineering.
- Source record identification.
- Relational database design.
- PostgreSQL bulk loading.
- Incremental loading and UPSERT.
- Staging table design.
- Idempotent processing.
- Transaction atomicity and rollback.
- Database isolation and safety.
- Streaming data reconciliation.
- Deterministic data fingerprinting.
- Performance measurement.
- Pipeline orchestration.
- SQL aggregations, CTEs and window functions.
- Automated testing and mocking.
- Regression testing.
- Statement coverage measurement.
- Dependency management and reproducibility.
- Git-based software development.

## Project Purpose

This is a continuously developed data engineering portfolio project focused on building, validating and documenting reliable data processing workflows using real-world retail transaction data.

The project emphasizes correctness, reproducibility, incremental processing, operational safety and measurable engineering outcomes.