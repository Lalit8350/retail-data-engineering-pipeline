
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


# --------------------------------------------------
# 1. PROJECT CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "SRC"
LOG_DIR = PROJECT_ROOT / "logs"

LOG_DIR.mkdir(parents=True, exist_ok=True)

LOG_FILE = LOG_DIR / "orchestrator.log"

PYTHON_EXECUTABLE = sys.executable

# Strict safety restrictions.
TEST_DATABASE = "retail_analytics_test"

TEST_CSV = (
    PROJECT_ROOT / "data" / "test" / "retail_test.csv"
)


# --------------------------------------------------
# 2. LOGGING CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger("pipeline_orchestrator")


# --------------------------------------------------
# 3. RUN AN INDIVIDUAL PIPELINE STAGE
# --------------------------------------------------

def run_stage(stage_name, script_path, environment):
    """Execute one pipeline script and stop if it fails."""

    logger.info("=" * 60)
    logger.info("Starting stage: %s", stage_name)
    logger.info("Script: %s", script_path.name)

    start_time = time.perf_counter()

    try:

        subprocess.run(
            [PYTHON_EXECUTABLE, str(script_path)],
            cwd=PROJECT_ROOT,
            env=environment,
            check=True,
        )

        duration = time.perf_counter() - start_time

        logger.info(
            "Stage completed successfully: %s",
            stage_name,
        )

        logger.info(
            "Stage duration: %.2f seconds",
            duration,
        )

        return duration

    except subprocess.CalledProcessError:

        duration = time.perf_counter() - start_time

        logger.exception(
            "Stage failed: %s after %.2f seconds",
            stage_name,
            duration,
        )

        raise


# --------------------------------------------------
# 4. MAIN PIPELINE ORCHESTRATION
# --------------------------------------------------

def main():

    pipeline_start = time.perf_counter()
    start_timestamp = datetime.now()

    logger.info("=" * 60)
    logger.info("RETAIL DATA ENGINEERING PIPELINE STARTED")
    logger.info("Start time: %s", start_timestamp)
    logger.info("Project directory: %s", PROJECT_ROOT)

    # Create a separate environment for child processes.
    environment = os.environ.copy()

    # Restrict database loading to the test database.
    environment["PIPELINE_DB_NAME"] = TEST_DATABASE

    # Restrict loading to synthetic test data.
    environment["CSV_PATH"] = str(TEST_CSV)

    logger.info(
        "Target database restricted to: %s",
        TEST_DATABASE,
    )

    logger.info(
        "Loading and verification CSV: %s",
        TEST_CSV,
    )

    # Define the pipeline execution order.
    stages = [
        (
            "DATA CLEANING AND VALIDATION",
            SRC_DIR / "clean_data.py",
        ),
        (
            "POSTGRESQL INCREMENTAL LOADING",
            SRC_DIR / "load_data.py",
        ),
        (
            "INDEPENDENT DATABASE VERIFICATION",
            SRC_DIR / "verify_test_load.py",
        ),
    ]

    total_stage_duration = 0.0
    completed_stages = 0

    try:

        # Check that the synthetic test CSV exists.
        if not TEST_CSV.is_file():
            raise FileNotFoundError(
                f"Synthetic test CSV not found: {TEST_CSV}"
            )

        # Check all required scripts before starting.
        for stage_name, script_path in stages:

            if not script_path.is_file():
                raise FileNotFoundError(
                    f"Required pipeline script not found: "
                    f"{script_path}"
                )

        logger.info(
            "Total pipeline stages: %s",
            len(stages),
        )

        # Execute stages sequentially.
        for stage_name, script_path in stages:

            duration = run_stage(
                stage_name,
                script_path,
                environment,
            )

            total_stage_duration += duration
            completed_stages += 1

        # All stages completed successfully.
        total_duration = (
            time.perf_counter() - pipeline_start
        )

        logger.info("=" * 60)
        logger.info("RETAIL DATA ENGINEERING PIPELINE COMPLETED")
        logger.info("Status: SUCCESS")

        logger.info(
            "Stages completed: %s/%s",
            completed_stages,
            len(stages),
        )

        logger.info(
            "Total execution time: %.2f seconds",
            total_duration,
        )

        logger.info(
            "Sum of stage execution times: %.2f seconds",
            total_stage_duration,
        )

        logger.info("End time: %s", datetime.now())
        logger.info("=" * 60)

    except Exception:

        total_duration = (
            time.perf_counter() - pipeline_start
        )

        logger.exception(
            "RETAIL DATA ENGINEERING PIPELINE FAILED "
            "after %.2f seconds",
            total_duration,
        )

        logger.error("Status: FAILED")

        logger.error(
            "Stages completed: %s/%s",
            completed_stages,
            len(stages),
        )

        logger.error("End time: %s", datetime.now())

        raise


# --------------------------------------------------
# 5. SCRIPT ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":

    try:
        main()

    except Exception:
        sys.exit(1)
