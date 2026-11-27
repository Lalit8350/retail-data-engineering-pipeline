
# Retail Data Engineering Pipeline

## Project Overview

This project implements a retail data engineering pipeline using Python,
pandas, PostgreSQL and SQL. It demonstrates data ingestion, cleaning,
data-quality validation, source record identification, incremental database
loading, pipeline orchestration and independent source-to-target
reconciliation.

The project is designed to demonstrate practical data engineering skills
through a real-world retail dataset and a controlled database testing
environment.

## Key Features

- Processing of 541,909 raw retail transaction records.
- Removal of 5,268 exact duplicate records.
- Validation of 536,641 cleaned transaction records.
- Persistent source record identifiers for the fixed source dataset.
- Source manifest creation and validation.
- PostgreSQL bulk loading using COPY.
- Temporary staging tables.
- Incremental loading using UPSERT.
- Idempotent loading and unchanged-record detection.
- Transaction rollback on loading failures.
- Pipeline orchestration with stage-level failure handling.
- Independent read-only source-to-target reconciliation.
- Structured logging and execution-time measurement.
- 106 passing automated tests.
- Pinned Python dependencies.
- Separate unit and dataset-dependent test execution.

## Tech Stack

| Technology | Purpose |
|---|---|
| Python 3.14.4 | Pipeline development |
| pandas | Data processing and transformation |
| NumPy | Numerical validation |
| PostgreSQL 18.6 | Relational data storage |
| SQL | Data analysis and database operations |
| Psycopg 3 | Python-to-PostgreSQL connectivity |
| python-dotenv | Environment configuration |
| openpyxl | Excel data ingestion |
| Pytest | Automated testing |
| pytest-cov | Statement coverage measurement |
| Git and GitHub | Version control |
| Ubuntu WSL | Development and execution environment |

## Dataset

The project uses the UCI Online Retail dataset, containing transactions
from a UK-based online retailer between December 2010 and December 2011.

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
| Unique source record identifiers | 536,641 |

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

The project currently contains two related execution paths.

### Full Dataset Processing

```text
Raw Online Retail Dataset
          |
          v
Source Data Inspection
          |
          v
Data Cleaning and Deduplication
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
Dataset Quality Tests
```

The existing full-dataset PostgreSQL table contains 536,641 records
and has been independently reconciled against the cleaned CSV.

### Automated Test Pipeline

```text
Python Pipeline Orchestrator
          |
          v
Full Dataset Cleaning and Validation
          |
          v
Synthetic Test CSV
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
Test Database
          |
          v
Independent Read-Only Reconciliation
          |
          v
Pipeline Status and Execution Logs
```

The orchestrator currently runs full-dataset cleaning followed by
loading and reconciliation of a separate synthetic test dataset.

The cleaned full dataset is not automatically loaded by the current
orchestrator.

Full-dataset incremental integration testing is planned for a future
milestone.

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
|   |-- load_data.py
|   |-- run_pipeline.py
|   `-- verify_test_load.py
|
|-- SQL/
|   `-- retail_analysis.sql
|
|-- Tests/
|   |-- test_clean_data.py
|   |-- test_load_data.py
|   |-- test_run_pipeline.py
|   `-- test_verify_test_load.py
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
| verify_source_ids.py | Reconcile source IDs and existing full-dataset records |
| create_test_data.py | Generate synthetic test data |
| load_data.py | Perform validated incremental PostgreSQL loading |
| run_pipeline.py | Coordinate pipeline stages and failure handling |
| verify_test_load.py | Independently reconcile synthetic source and target records |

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

Potentially problematic business records are flagged rather than
automatically deleted.

### Data-Quality Findings

| Quality condition | Records |
|---|---:|
| Cancellation records | 9,251 |
| Missing customer IDs | 135,037 |
| Missing descriptions | 1,455 |
| Non-positive quantities | 10,587 |
| Non-positive unit prices | 2,512 |

These conditions can overlap. Their counts should not be added together
to calculate a total number of affected records.

## Source Record Identification

Each retained record is assigned a source record identifier.

Example:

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

The identifiers are positional and designed for the fixed source dataset.
They are not a general-purpose identity strategy for arbitrarily reordered
or changing source files.

## PostgreSQL Database Design

The project uses two existing PostgreSQL databases.

| Database | Purpose |
|---|---|
| retail_analytics | Existing full-dataset analytical database |
| retail_analytics_test | Isolated synthetic loading and reconciliation tests |

The retail transaction table includes:

- Database-generated transaction identity.
- Unique source record identifier.
- Retail transaction attributes.
- Data-quality flags.
- Calculated line amount.

The incremental loader and independent test verifier are currently
restricted to retail_analytics_test.

Production loading is intentionally disabled.

## Incremental Loading

The incremental loader uses PostgreSQL COPY to transfer validated records
into a temporary staging table.

The loading process includes:

1. Explicit database safety validation.
2. CSV schema validation.
3. Source identifier validation.
4. Data-type conversion.
5. Temporary staging table creation.
6. Bulk transfer using PostgreSQL COPY.
7. Staging record-count and identifier validation.
8. Classification of inserted, updated and unchanged records.
9. UPSERT using ON CONFLICT.
10. Target integrity and business-value validation.
11. Transaction commit or rollback.

Existing records are updated only when their business values differ.

Unchanged records are skipped, and existing database-generated
transaction identities are preserved.

The loader does not delete historical records.

### Incremental Loading Test Results

The following behaviours have been verified using a real isolated
PostgreSQL test database.

| Scenario | Inserted | Updated | Skipped | Target records |
|---|---:|---:|---:|---:|
| Initial synthetic load | 3 | 0 | 0 | 3 |
| Incremental load | 1 | 1 | 2 | 4 |
| Idempotent rerun | 0 | 0 | 4 | 4 |

Additional tests verified invalid input rejection and transaction rollback
following a simulated database constraint violation.

## Pipeline Orchestration

The Python orchestrator coordinates three sequential stages:

1. Data cleaning and validation.
2. PostgreSQL incremental loading of synthetic test records.
3. Independent database verification.

The orchestrator provides:

- Explicit test database and CSV configuration.
- Stage execution ordering.
- Subprocess execution.
- Stage-level execution timing.
- Total pipeline execution timing.
- Failure propagation.
- Prevention of subsequent stage execution after a failure.
- Final success or failure reporting.

A successful local orchestration run completed all three stages in
approximately 20 seconds.

Execution time depends on the hardware and environment.

## Independent Data Reconciliation

The independent verifier compares the synthetic source CSV against
the records stored in PostgreSQL.

It validates:

- Expected and actual record counts.
- Missing source identifiers.
- Unexpected source identifiers.
- Duplicate source identifiers.
- All 14 business columns.
- Decimal values.
- Integer values.
- Boolean flags.
- Timestamp values.
- Missing values.

Database reconciliation uses a read-only transaction.

The latest successful synthetic reconciliation verified:

| Metric | Result |
|---|---:|
| Expected records | 4 |
| Actual records | 4 |
| Missing source IDs | 0 |
| Unexpected source IDs | 0 |
| Column value mismatches | 0 |

The current verifier requires an exact match between the synthetic CSV
and the entire test table.

It is not yet designed for reconciliation of incremental batches against
a target containing additional historical records.

Independent verification occurs after the loader commits its transaction.
It detects inconsistencies but does not reverse an already committed load.

## Logging and Monitoring

The pipeline generates local log files.

| Log file | Purpose |
|---|---|
| logs/pipeline.log | Incremental loading and validation |
| logs/orchestrator.log | Stage execution, timing and pipeline status |
| logs/verification.log | Independent reconciliation results |

Log files are excluded from Git version control.

## Installation

### Prerequisites

- Python 3.14.4 for the validated environment.
- PostgreSQL for database integration testing.
- Git.
- Ubuntu or Ubuntu WSL for the validated development workflow.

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

Direct dependencies are pinned to the versions used in the validated
development environment.

Transitive dependencies are not fully locked.

## Environment Configuration

Database credentials must be configured locally in a .env file.

Example configuration:

```dotenv
DB_HOST=your_database_host
DB_PORT=5432
DB_NAME=retail_analytics
DB_USER=your_database_user
DB_PASSWORD=your_database_password
```

Replace the placeholders with local database configuration.

DB_NAME is retained for existing project scripts. The incremental
loader and test verifier require PIPELINE_DB_NAME to explicitly select
the permitted test database.

Never commit database passwords or the .env file to GitHub.

## Running Automated Tests

The isolated unit tests do not require PostgreSQL, a local .env file
or the retail dataset.

### Run Isolated Unit Tests

```bash
python -m pytest -m "not dataset" -q
```

Expected result:

```text
79 passed, 27 deselected
```

### Run Dataset-Dependent Tests

The cleaned CSV and source manifest must already exist locally.

```bash
python -m pytest -m dataset -q
```

Expected result:

```text
27 passed, 79 deselected
```

### Run the Complete Test Suite

```bash
python -m pytest -v
```

### Run Tests with Coverage

```bash
python -m pytest -q --cov=SRC --cov-report=term-missing
```

## Automated Testing Results

Validated on November 27, 2026.

| Test category | Passing tests |
|---|---:|
| Dataset quality and source manifest | 27 |
| Pipeline orchestration | 13 |
| Incremental loader | 25 |
| Independent reconciliation | 41 |
| Total | 106 |

All 106 tests passed.

### Statement Coverage

| Component | Coverage |
|---|---:|
| Incremental loader | 95% |
| Pipeline orchestrator | 95% |
| Independent reconciliation | 97% |
| Overall SRC directory | 51% |

The dataset-dependent tests validate generated data rather than directly
executing the cleaning source code.

Database-related unit tests use mocks to validate application behaviour
without requiring live database connections.

Mocked tests complement but do not replace PostgreSQL integration tests.

One known pandas warning occurs during the intentional invalid invoice
date test. The test passes because the invalid input is correctly rejected.

## Reproducibility Validation

The isolated test suite was successfully executed in a separate Python
virtual environment.

An additional validation copied only source files, tests and dependency
configuration into a temporary directory without:

- Local retail datasets.
- A local .env file.
- A live database connection.

All 79 isolated unit tests passed in that environment.

This validates isolated test execution, not complete pipeline
reproducibility on a newly configured machine.

## Running the Test Pipeline

The orchestrator requires:

- The original local retail dataset.
- A valid source manifest.
- The synthetic test CSV.
- A configured PostgreSQL test database.
- Valid local database credentials.

After these prerequisites are configured, run:

```bash
python SRC/run_pipeline.py
```

The orchestrator explicitly selects retail_analytics_test and the
synthetic test CSV.

The existing run_pipeline.sh is a legacy, machine-specific loader
launcher. It is not the recommended entry point for the current
three-stage orchestrator.

## SQL Analysis

PostgreSQL is used to analyse the processed retail transaction data.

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

The product PAPER CRAFT, LITTLE BIRDIE had a transaction of 80,995
units worth GBP 168,469.60 and a corresponding cancellation of
-80,995 units worth GBP -168,469.60.

The two records offset each other, producing a net quantity and net
line amount of zero for those records.

### Manual Adjustments

The analysis identified 31 manual cancellation records with absolute
line amounts greater than GBP 1,000.

Their combined absolute amount was GBP 106,760.41.

These records were flagged for further investigation rather than
automatically classified as data errors.

## Database Safety

The project includes explicit safety restrictions:

- The incremental loader is restricted to retail_analytics_test.
- The actual connected database is verified before loading.
- The independent verifier uses a read-only transaction.
- The verifier accepts only the designated synthetic test CSV.
- Database credentials are excluded from Git.
- Automated unit tests use mocked database connections.
- The existing full-dataset analytical database is not modified by
  the current incremental test pipeline.

Historical backfill and verification utilities have separate purposes.
Review their configuration and behaviour before executing them.

## Current Project Status

### Completed

- Source-data inspection.
- Data cleaning and transformation.
- Data-quality validation.
- Source identifier and manifest management.
- Full-dataset PostgreSQL storage.
- Full-dataset source-to-target verification.
- Analytical SQL queries.
- Incremental loading with synthetic integration tests.
- Transaction rollback testing.
- Idempotency testing.
- Python pipeline orchestration.
- Independent synthetic dataset reconciliation.
- Structured pipeline logging.
- Automated unit and dataset quality testing.
- Dependency management.
- Fresh-environment isolated test validation.

### Planned Improvements

- Full-dataset incremental integration testing in an isolated database.
- Stronger validation of empty inputs and malformed customer IDs.
- Import-safe refactoring of data-cleaning components.
- Expanded source-code and integration test coverage.
- Apache Airflow orchestration.
- Docker containerization.
- Dimensional modelling and data warehousing.
- Cloud integration.
- GitHub Actions CI/CD.
- Expanded architecture and deployment documentation.

## Current Limitations

- Incremental loading has been integration-tested using synthetic
  records, not the complete cleaned dataset.
- The current orchestrator uses separate full-dataset cleaning and
  synthetic loading paths.
- Source identifiers depend on the fixed source dataset and its
  retained row order.
- The current reconciliation implementation expects an exact
  synthetic source-to-target table match.
- Some source modules have no measured statement coverage.
- Direct dependencies are pinned, but transitive dependencies are
  not fully locked.
- Full fresh-machine database and pipeline setup is not yet automated.
- Apache Airflow, Docker, cloud deployment and CI/CD are planned
  rather than implemented.

## Key Learning Outcomes

This project demonstrates practical experience with:

- Python-based ETL development.
- Data cleaning and transformation.
- Data-quality engineering.
- Source record identification.
- Relational database design.
- PostgreSQL bulk loading.
- Incremental loading and UPSERT.
- Idempotency and transaction management.
- Pipeline orchestration.
- Independent data reconciliation.
- SQL aggregations, CTEs and window functions.
- Automated testing and mocking.
- Statement coverage measurement.
- Dependency management and reproducibility.
- Git-based software development.

## Project Purpose

This is a continuously developed data engineering portfolio project
focused on building, validating and documenting reliable data
processing workflows using real-world retail transaction data.
