import subprocess
import sys

from unittest.mock import patch

import pytest

import SRC.run_pipeline as pipeline


# --------------------------------------------------
# 1. TEST CONFIGURATION
# --------------------------------------------------

EXPECTED_SCRIPTS = [
    "clean_data.py",
    "load_data.py",
    "verify_test_load.py",
]


# --------------------------------------------------
# 2. ISOLATED TEST FIXTURE
# --------------------------------------------------

@pytest.fixture
def isolated_pipeline(tmp_path, monkeypatch):

    src_dir = tmp_path / "SRC"
    src_dir.mkdir()

    for script in EXPECTED_SCRIPTS:

        (src_dir / script).write_text(
            "# Synthetic test script\n",
            encoding="utf-8",
        )

    test_csv = tmp_path / "retail_test.csv"

    test_csv.write_text(
        "source_record_id\nTEST000001\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        pipeline,
        "PROJECT_ROOT",
        tmp_path,
    )

    monkeypatch.setattr(
        pipeline,
        "SRC_DIR",
        src_dir,
    )

    monkeypatch.setattr(
        pipeline,
        "TEST_CSV",
        test_csv,
    )

    return tmp_path


# --------------------------------------------------
# 3. SUCCESSFUL PIPELINE EXECUTION
# --------------------------------------------------

def test_pipeline_success(isolated_pipeline):

    with patch.object(
        pipeline,
        "run_stage",
        return_value=0.1,
    ) as mocked_stage:

        pipeline.main()

        assert mocked_stage.call_count == 3


def test_pipeline_stage_order(isolated_pipeline):

    with patch.object(
        pipeline,
        "run_stage",
        return_value=0.1,
    ) as mocked_stage:

        pipeline.main()

        actual_scripts = [
            call.args[1].name
            for call in mocked_stage.call_args_list
        ]

        assert actual_scripts == EXPECTED_SCRIPTS


# --------------------------------------------------
# 4. DATABASE SAFETY VALIDATION
# --------------------------------------------------

def test_pipeline_forces_test_database(
    isolated_pipeline,
    monkeypatch,
):

    monkeypatch.setenv(
        "PIPELINE_DB_NAME",
        "retail_analytics",
    )

    with patch.object(
        pipeline,
        "run_stage",
        return_value=0.1,
    ) as mocked_stage:

        pipeline.main()

        for call in mocked_stage.call_args_list:

            environment = call.args[2]

            assert (
                environment["PIPELINE_DB_NAME"]
                == "retail_analytics_test"
            )


def test_pipeline_forces_test_csv(
    isolated_pipeline,
    monkeypatch,
):

    monkeypatch.setenv(
        "CSV_PATH",
        "/unsafe/production.csv",
    )

    with patch.object(
        pipeline,
        "run_stage",
        return_value=0.1,
    ) as mocked_stage:

        pipeline.main()

        for call in mocked_stage.call_args_list:

            environment = call.args[2]

            assert (
                environment["CSV_PATH"]
                == str(pipeline.TEST_CSV)
            )


# --------------------------------------------------
# 5. PIPELINE FAILURE HANDLING
# --------------------------------------------------

@pytest.mark.parametrize(
    "failure_index",
    [0, 1, 2],
)
def test_pipeline_stops_after_failure(
    isolated_pipeline,
    failure_index,
):

    failed_script = EXPECTED_SCRIPTS[
        failure_index
    ]

    outcomes = [0.1] * failure_index + [
        subprocess.CalledProcessError(
            1,
            [failed_script],
        )
    ]

    with patch.object(
        pipeline,
        "run_stage",
        side_effect=outcomes,
    ) as mocked_stage:

        with pytest.raises(
            subprocess.CalledProcessError
        ):

            pipeline.main()

        attempted_scripts = [
            call.args[1].name
            for call in mocked_stage.call_args_list
        ]

        assert attempted_scripts == (
            EXPECTED_SCRIPTS[:failure_index + 1]
        )


# --------------------------------------------------
# 6. MISSING FILE VALIDATION
# --------------------------------------------------

def test_missing_test_csv(
    isolated_pipeline,
):

    pipeline.TEST_CSV.unlink()

    with patch.object(
        pipeline,
        "run_stage",
    ) as mocked_stage:

        with pytest.raises(FileNotFoundError):

            pipeline.main()

        mocked_stage.assert_not_called()


@pytest.mark.parametrize(
    "missing_script",
    EXPECTED_SCRIPTS,
)
def test_missing_pipeline_script(
    isolated_pipeline,
    missing_script,
):

    script_path = (
        pipeline.SRC_DIR / missing_script
    )

    script_path.unlink()

    with patch.object(
        pipeline,
        "run_stage",
    ) as mocked_stage:

        with pytest.raises(FileNotFoundError):

            pipeline.main()

        mocked_stage.assert_not_called()


# --------------------------------------------------
# 7. INDIVIDUAL STAGE EXECUTION
# --------------------------------------------------

def test_run_stage_success(
    isolated_pipeline,
):

    script_path = (
        pipeline.SRC_DIR / "clean_data.py"
    )

    environment = {
        "PIPELINE_DB_NAME": "retail_analytics_test"
    }

    with patch.object(
        pipeline.subprocess,
        "run",
    ) as mocked_subprocess:

        duration = pipeline.run_stage(
            "TEST STAGE",
            script_path,
            environment,
        )

        mocked_subprocess.assert_called_once_with(
            [
                sys.executable,
                str(script_path),
            ],
            cwd=pipeline.PROJECT_ROOT,
            env=environment,
            check=True,
        )

        assert duration >= 0


def test_run_stage_failure(
    isolated_pipeline,
):

    script_path = (
        pipeline.SRC_DIR / "clean_data.py"
    )

    with patch.object(
        pipeline.subprocess,
        "run",
        side_effect=subprocess.CalledProcessError(
            7,
            ["clean_data.py"],
        ),
    ):

        with pytest.raises(
            subprocess.CalledProcessError
        ) as error:

            pipeline.run_stage(
                "FAILED TEST STAGE",
                script_path,
                {},
            )

        assert error.value.returncode == 7