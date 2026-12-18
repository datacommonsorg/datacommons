# Copyright 2026 Google LLC.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import json
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner
from datacommons_admin.admin_cli import admin

_REPORT_URI = (
    "gs://mock-bucket/ingestion/internal/datacommons/preprocessor_reports/"
    "exec-123/ingestion_report.json"
)
_REPORT = {
    "run": {"workflowExecutionId": "exec-123", "mode": "DRY_RUN", "status": "SUCCESS"},
    "folders": [
        {
            "folderName": "oecd",
            "summary": {
                "files": {"count": 2},
                "provenanceCount": 1,
                "observations": 1200,
                "nodes": {"count": 3},
            },
            "provenances": [
                {
                    "id": "oecdProv",
                    "fileCount": 2,
                    "observations": 1200,
                    "dateRange": {"min": "2005", "max": "2021"},
                    "nodes": {"count": 3},
                }
            ],
        }
    ],
}


def _serve_workflows_api(session) -> None:
    """Answers GET calls with an ACTIVE execution; POST still starts exec-123."""
    started = session.request.return_value

    def request(method, url, **kwargs):
        if method == "POST":
            return started
        resp = MagicMock(ok=True, status_code=200)
        resp.json.return_value = {
            "state": "ACTIVE",
            "status": {
                "currentSteps": [{"routine": "main", "step": "run_preprocessing"}]
            },
        }
        return resp

    session.request.side_effect = request


def _post_calls(session) -> list:
    return [c for c in session.request.call_args_list if c.args[0] == "POST"]


def _started_argument(session) -> dict:
    """The argument the CLI started the workflow with."""
    (post,) = _post_calls(session)
    return json.loads(post.kwargs["json"]["argument"])


@pytest.mark.usefixtures("mock_terraform_ingest", "mock_job_session")
def test_ingest_start_success(
    runner: CliRunner,
) -> None:
    result = runner.invoke(admin, ["ingest", "start", "--imports", "mock-import"])
    assert result.exit_code == 0
    assert "Successfully started ingestion workflow!" in result.output
    assert "Execution ID: exec-123" in result.output
    assert (
        "Execution console link: https://console.cloud.google.com/workflows/workflow/us-central1/mock-workflow/execution/exec-123/summary?project=mock-proj"
        in result.output
    )


def test_ingest_start_fails_without_imports_flag(runner: CliRunner) -> None:
    result = runner.invoke(admin, ["ingest", "start"])
    assert result.exit_code != 0
    assert "Missing option '--imports'" in result.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_show_config_success(runner: CliRunner) -> None:
    result = runner.invoke(admin, ["ingest", "show-config"])
    assert result.exit_code == 0
    assert "Current ingestion job configuration:" in result.output
    assert "PROJECT_ID: mock-proj" in result.output
    assert "REGION: us-central1" in result.output
    assert "GCS_BUCKET: mock-bucket" in result.output


@pytest.mark.usefixtures("mock_terraform_spanner")
def test_ingest_show_config_marks_missing_outputs_unset(runner: CliRunner) -> None:
    result = runner.invoke(admin, ["ingest", "show-config"])
    assert result.exit_code == 0
    assert "GCP_SPANNER_INSTANCE_ID: mock-instance" in result.output
    assert "GCP_SPANNER_DATABASE_NAME: mock-db" in result.output
    assert "GCS_BUCKET: [UNSET]" in result.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_with_imports_success(
    mock_job_session,
    runner: CliRunner,
) -> None:
    result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd,doubleup"])
    assert result.exit_code == 0
    assert "Successfully started ingestion workflow!" in result.output

    expected_arg = {
        "imports": ["oecd", "doubleup"],
        "mode": "INGEST",
    }

    # Verify the API was called with the correct argument
    (post,) = _post_calls(mock_job_session)
    assert post.kwargs["timeout"] == 300
    assert _started_argument(mock_job_session) == expected_arg


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_fails_on_a_response_without_an_execution_name(
    runner: CliRunner, mock_job_session
) -> None:
    mock_job_session.request.return_value.json.return_value = {}
    result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd"])

    assert result.exit_code == 1
    assert "Unexpected response from the Workflows API: {}" in result.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_dry_run_sends_dry_run_mode(
    runner: CliRunner, mock_job_session
) -> None:
    _serve_workflows_api(mock_job_session)
    result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert _started_argument(mock_job_session) == {
        "imports": ["oecd"],
        "mode": "DRY_RUN",
    }


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_dry_run_without_wait_prints_the_view_hint(
    runner: CliRunner, mock_job_session
) -> None:
    _serve_workflows_api(mock_job_session)
    with patch("datacommons_admin.ingest.report.read_report") as read:
        result = runner.invoke(
            admin, ["ingest", "start", "--imports", "oecd", "--dry-run"]
        )

    assert result.exit_code == 0, result.output
    assert (
        "The pre-ingestion summary will be ready shortly. "
        "View it with: datacommons admin ingest view --workflow_id=exec-123"
    ) in result.output
    read.assert_not_called()


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_dry_run_with_wait_prints_the_report(
    runner: CliRunner, mock_job_session
) -> None:
    _serve_workflows_api(mock_job_session)
    with patch(
        "datacommons_admin.ingest.report.read_report", return_value=_REPORT
    ) as read:
        result = runner.invoke(
            admin, ["ingest", "start", "--imports", "oecd", "--dry-run", "--wait"]
        )

    assert result.exit_code == 0, result.output
    read.assert_called_with(_REPORT_URI, "mock-proj")
    assert "DRY RUN" in result.output
    assert "1,200 observations · 2005 – 2021" in result.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_with_wait_prints_the_report(
    runner: CliRunner, mock_job_session
) -> None:
    _serve_workflows_api(mock_job_session)
    ingested = {**_REPORT, "run": {**_REPORT["run"], "mode": "INGEST"}}
    with patch(
        "datacommons_admin.ingest.report.read_report", return_value=ingested
    ) as read:
        result = runner.invoke(
            admin, ["ingest", "start", "--imports", "oecd", "--wait"]
        )

    assert result.exit_code == 0, result.output
    read.assert_called_with(_REPORT_URI, "mock-proj")
    assert "INGEST" in result.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_without_wait_does_not_poll_for_report(
    runner: CliRunner, mock_job_session
) -> None:
    with patch("datacommons_admin.ingest.report.read_report") as read:
        result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd"])

    assert result.exit_code == 0, result.output
    assert _started_argument(mock_job_session)["mode"] == "INGEST"
    read.assert_not_called()
    get_calls = [
        c for c in mock_job_session.request.call_args_list if c.args[0] == "GET"
    ]
    assert len(get_calls) == 1
    assert get_calls[0].args[1].endswith("?view=FULL")


@pytest.mark.usefixtures("mock_terraform_ingest", "mock_job_session")
def test_ingest_view_prints_the_report(runner: CliRunner) -> None:
    with patch("datacommons_admin.ingest.report.read_report", return_value=_REPORT):
        result = runner.invoke(admin, ["ingest", "view", "--workflow_id=exec-123"])

    assert result.exit_code == 0, result.output
    assert "exec-123" in result.output
    assert f"Full report: {_REPORT_URI}" in result.output
    assert (
        "Workflow link: https://console.cloud.google.com/workflows/workflow/"
        "us-central1/mock-workflow/execution/exec-123/summary?project=mock-proj"
    ) in result.output


@pytest.mark.usefixtures("mock_terraform_ingest", "mock_job_session")
def test_ingest_view_without_a_report_fails(runner: CliRunner) -> None:
    with patch("datacommons_admin.ingest.report.read_report", return_value=None):
        result = runner.invoke(admin, ["ingest", "view", "--workflow_id=exec-123"])

    assert result.exit_code != 0
    assert (
        f"No ingestion report found at {_REPORT_URI}. The run may still be "
        "preprocessing, may have failed before writing a report, or the "
        "workflow ID may be wrong."
    ) in result.output


@pytest.mark.usefixtures("mock_terraform_ingest", "mock_job_session")
def test_ingest_view_of_a_failed_run_exits_with_an_error(runner: CliRunner) -> None:
    failed = {**_REPORT, "run": {**_REPORT["run"], "status": "FAILURE"}}
    with patch("datacommons_admin.ingest.report.read_report", return_value=failed):
        result = runner.invoke(admin, ["ingest", "view", "--workflow_id=exec-123"])

    assert result.exit_code == 1
    assert "FAILURE" in result.output


def _mock_tf_with_version(dcp_version: str | None) -> str:
    outputs = {
        "storage_artifacts_bucket_name": {"value": "mock-bucket"},
        "ingestion_artifacts_path": {"value": "ingestion/internal"},
        "ingestion_workflow_service_account_email": {"value": "mock-orch-sa@mock.com"},
        "ingestion_service_url": {"value": "https://mock-helper"},
        "project_id": {"value": "mock-proj"},
        "region": {"value": "us-central1"},
        "ingestion_workflow_name": {"value": "mock-workflow"},
    }
    if dcp_version is not None:
        outputs["dcp_version"] = {"value": dcp_version}
    return json.dumps(outputs)


def test_ingest_start_blocks_on_version_mismatch_without_calling_workflows(
    runner: CliRunner, mock_job_session
) -> None:
    # Test: Fail-fast CLI vs Terraform version check on ingest start.
    # Situation: Deployed infrastructure is v1.0.0 while CLI is newer.
    # Expectation: Exits non-zero with remediation and never calls Workflows API.
    with (
        patch(
            "datacommons_admin.core.terraform.state.shutil.which",
            return_value="terraform",
        ),
        patch(
            "datacommons_admin.core.terraform.state.subprocess.run",
            return_value=MagicMock(stdout=_mock_tf_with_version("1.0.0")),
        ),
    ):
        result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd"])

    assert result.exit_code != 0
    assert "Version mismatch:" in result.output
    assert "uvx datacommons-cli==1.0.0 admin ingest start ..." in result.output
    mock_job_session.request.assert_not_called()


def test_ingest_start_allows_env_override_with_warning(
    runner: CliRunner, mock_job_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DC_SKIP_VERSION_CHECK", "1")
    with (
        patch(
            "datacommons_admin.core.terraform.state.shutil.which",
            return_value="terraform",
        ),
        patch(
            "datacommons_admin.core.terraform.state.subprocess.run",
            return_value=MagicMock(stdout=_mock_tf_with_version("1.0.0")),
        ),
    ):
        result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd"])

    assert result.exit_code == 0, result.output
    assert "Warning: DC_SKIP_VERSION_CHECK is set" in result.output
    assert len(_post_calls(mock_job_session)) == 1
    assert _started_argument(mock_job_session) == {
        "imports": ["oecd"],
        "mode": "INGEST",
        "skipVersionCheck": True,
    }
    get_calls = [
        c for c in mock_job_session.request.call_args_list if c.args[0] == "GET"
    ]
    assert get_calls == []


def test_ingest_view_and_show_config_remain_unblocked_on_version_mismatch(
    runner: CliRunner,
) -> None:
    # Test: Read-only commands stay usable during an upgrade.
    # Situation: Deployed Terraform state is v1.0.0 (mismatched with CLI).
    # Expectation: Both ingest view and ingest show-config succeed.
    with (
        patch(
            "datacommons_admin.core.terraform.state.shutil.which",
            return_value="terraform",
        ),
        patch(
            "datacommons_admin.core.terraform.state.subprocess.run",
            return_value=MagicMock(stdout=_mock_tf_with_version("1.0.0")),
        ),
        patch("datacommons_admin.ingest.report.read_report", return_value=_REPORT),
    ):
        view_res = runner.invoke(admin, ["ingest", "view", "--workflow_id=exec-123"])
        cfg_res = runner.invoke(admin, ["ingest", "show-config"])

    assert view_res.exit_code == 0, view_res.output
    assert cfg_res.exit_code == 0, cfg_res.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_wait_surfaces_workflow_error_when_failed_without_report(
    runner: CliRunner, mock_job_session
) -> None:
    # Test: Workflow error surfacing on ingest start --wait.
    # Situation: Execution transitions to FAILED before writing a report.
    # Expectation: CLI surfaces the workflow error payload in the terminal.
    started = mock_job_session.request.return_value

    def request(method, url, **kwargs):
        if method == "POST":
            return started
        resp = MagicMock(ok=True, status_code=200)
        resp.json.return_value = {
            "state": "FAILED",
            "error": {
                "payload": "Database schema is missing required migration.",
                "context": "in step verify_schema",
            },
        }
        return resp

    mock_job_session.request.side_effect = request
    with patch("datacommons_admin.ingest.report.read_report", return_value=None):
        result = runner.invoke(
            admin, ["ingest", "start", "--imports", "oecd", "--wait"]
        )

    assert result.exit_code != 0
    assert "Database schema is missing required migration." in result.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_fails_in_terminal_when_verify_schema_fails(
    runner: CliRunner, mock_job_session
) -> None:
    # Test: Startup schema check failure surfaced without --wait.
    # Situation: Workflow fails in verify_schema with a migrate-db error payload.
    # Expectation: CLI exits non-zero with the error and never prints success.
    started = mock_job_session.request.return_value
    responses = iter(
        [
            {
                "state": "ACTIVE",
                "status": {
                    "currentSteps": [{"routine": "main", "step": "verify_schema"}]
                },
            },
            {
                "state": "FAILED",
                "error": {
                    "payload": "Database schema is missing required migration 2026-09-14T19:53:25Z. Run 'datacommons admin migrate-db' before starting ingestion.",
                },
            },
        ]
    )

    def request(method, url, **kwargs):
        if method == "POST":
            return started
        resp = MagicMock(ok=True, status_code=200)
        resp.json.return_value = next(responses)
        return resp

    mock_job_session.request.side_effect = request
    with patch("datacommons_admin.ingest.ingest_cli.time.sleep"):
        result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd"])

    assert result.exit_code != 0
    assert "datacommons admin migrate-db" in result.output
    assert "Successfully started ingestion workflow!" not in result.output


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_waits_for_verify_schema_step_to_advance(
    runner: CliRunner, mock_job_session
) -> None:
    # Test: Startup schema polling waits until verify_schema completes.
    # Situation: First poll is in verify_schema; second poll is in run_preprocessing.
    # Expectation: CLI polls twice and then prints success.
    started = mock_job_session.request.return_value
    responses = iter(
        [
            {
                "state": "ACTIVE",
                "status": {
                    "currentSteps": [{"routine": "main", "step": "verify_schema"}]
                },
            },
            {
                "state": "ACTIVE",
                "status": {
                    "currentSteps": [{"routine": "main", "step": "run_preprocessing"}]
                },
            },
        ]
    )

    def request(method, url, **kwargs):
        if method == "POST":
            return started
        resp = MagicMock(ok=True, status_code=200)
        resp.json.return_value = next(responses)
        return resp

    mock_job_session.request.side_effect = request
    with patch("datacommons_admin.ingest.ingest_cli.time.sleep") as mock_sleep:
        result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd"])

    assert result.exit_code == 0, result.output
    assert "Successfully started ingestion workflow!" in result.output
    mock_sleep.assert_called_once()


@pytest.mark.usefixtures("mock_terraform_ingest")
def test_ingest_start_warns_on_verify_schema_timeout(
    runner: CliRunner, mock_job_session
) -> None:
    # Test: Startup schema polling does not hang past timeout cap.
    # Situation: Workflow stays in verify_schema until deadline expires.
    # Expectation: Prints warning with console link and exits 0.
    started = mock_job_session.request.return_value

    def request(method, url, **kwargs):
        if method == "POST":
            return started
        resp = MagicMock(ok=True, status_code=200)
        resp.json.return_value = {
            "state": "ACTIVE",
            "status": {"currentSteps": [{"routine": "main", "step": "verify_schema"}]},
        }
        return resp

    mock_job_session.request.side_effect = request
    with (
        patch(
            "datacommons_admin.ingest.ingest_cli._SCHEMA_VERIFY_TIMEOUT_SECONDS", 0.0
        ),
        patch("datacommons_admin.ingest.ingest_cli.time.sleep"),
    ):
        result = runner.invoke(admin, ["ingest", "start", "--imports", "oecd"])

    assert result.exit_code == 0, result.output
    assert "Timed out waiting for startup schema verification" in result.output
    assert "Successfully started ingestion workflow!" in result.output
