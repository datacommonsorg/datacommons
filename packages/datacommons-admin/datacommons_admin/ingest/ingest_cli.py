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

import re
import time

import click
from rich.console import Console

from datacommons_admin.core.clients import IngestionJobClient, IngestionMode
from datacommons_admin.core.clients.ingestion_job_client import format_workflow_error
from datacommons_admin.core.terraform.models import TerraformOutputs
from datacommons_admin.core.terraform.state import get_terraform_outputs
from datacommons_admin.core.version_check import (
    check_cli_matches_deployment,
    should_skip_version_check,
)
from datacommons_admin.ingest import report as report_lib

_EXECUTION_PATTERN = (
    r"projects/([^/]+)/locations/([^/]+)/workflows/([^/]+)/executions/([^/]+)"
)
_SCHEMA_VERIFY_TIMEOUT_SECONDS = 60.0
_SCHEMA_VERIFY_POLL_INTERVAL_SECONDS = 1.5
_STARTUP_VERIFY_STEPS = frozenset(
    {
        "init",
        "validate_mode",
        "verify_schema",
        "log_skip_schema_check",
        "call_verify_schema_api",
        "extract_schema_error",
        "raise_schema_error",
    }
)


@click.group(name="ingest")
def ingest() -> None:
    """Manage data ingestion jobs."""


@ingest.command(name="start")
@click.option(
    "--imports",
    "imports",
    required=True,
    help="The names of the imports to run (comma-separated).",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Run ingestion in dry-run mode: nothing is written to the database, "
    "but an ingestion report is produced.",
)
@click.option(
    "--wait/--no-wait",
    default=False,
    show_default=True,
    help="--wait waits for the ingestion summary and prints it. A normal "
    "ingestion keeps loading into Spanner after that.",
)
@click.pass_context
def start(ctx: click.Context, *, imports: str, dry_run: bool, wait: bool) -> None:
    """Start a data ingestion job execution."""
    click.secho("Datacommons Admin Ingest Start", fg="cyan", bold=True)
    click.secho(
        "Fetching ingestion configuration from Terraform outputs...",
        fg="bright_black",
    )
    tf = get_terraform_outputs(state_params=ctx.obj or {})
    skip_checks = should_skip_version_check()
    check_cli_matches_deployment(tf, command_hint="ingest start ...")

    click.secho(f"Found workflow: {tf.ingestion_workflow_name}", fg="green")
    click.secho(
        f"Found workflow service account: {tf.ingestion_workflow_service_account_email}",
        fg="green",
    )
    click.secho(f"Found GCP project ID: {tf.project_id}", fg="green")
    click.secho(f"Found GCP region: {tf.region}", fg="green")

    client = IngestionJobClient(
        workflow_name=tf.ingestion_workflow_name,
        service_account_email=tf.ingestion_workflow_service_account_email,
        project_id=tf.project_id,
        location=tf.region,
    )

    click.secho(
        f"Starting Cloud Workflow '{tf.ingestion_workflow_name}' via Executions API (this may take a few moments)...",
        fg="bright_black",
    )
    # Returns the new execution resource right away, not the workflow's result.
    result = client.start_workflow(
        imports=imports,
        mode=IngestionMode.DRY_RUN if dry_run else IngestionMode.INGEST,
        skip_version_check=skip_checks,
    )

    # A successful start returns the execution name
    # projects/<project>/locations/<region>/workflows/<workflow>/executions/<id>.
    # Its parts make the console link and the ID that names the report.
    exec_match = re.match(_EXECUTION_PATTERN, result.get("name", ""))
    if not exec_match:
        raise click.ClickException(
            f"Unexpected response from the Workflows API: {result}"
        )

    exec_id = exec_match.group(4)
    execution_url = _execution_url(tf, exec_id)

    if not skip_checks:
        _wait_for_schema_verification(client, exec_id, execution_url)

    click.secho("Successfully started ingestion workflow!", fg="green", bold=True)
    click.secho("Execution ID: ", fg="cyan", bold=True, nl=False)
    click.secho(exec_id, fg="green")
    click.secho("Execution console link: ", fg="cyan", bold=True, nl=False)
    click.secho(execution_url, fg="blue", underline=True)

    click.echo(
        "The pre-ingestion summary will be ready shortly. "
        f"View it with: datacommons admin ingest view --workflow_id={exec_id}"
    )
    if wait:
        _wait_for_and_print_report(ctx, tf, client, exec_id)


@ingest.command(name="view")
@click.option(
    "--workflow_id", required=True, help="The workflow execution ID of the run."
)
@click.pass_context
def view(ctx: click.Context, workflow_id: str) -> None:
    """Print the ingestion report of a previous run, without starting a new one."""
    click.secho(
        "Fetching ingestion configuration from Terraform outputs...",
        fg="bright_black",
    )
    tf = get_terraform_outputs(state_params=ctx.obj or {})
    uri = _report_uri(tf, workflow_id)
    found = report_lib.read_report(uri, tf.project_id)
    if found is None:
        raise click.ClickException(
            f"No ingestion report found at {uri}. The run may still be "
            "preprocessing, may have failed before writing a report, or the "
            "workflow ID may be wrong."
        )
    _print_report(ctx, found, uri, _execution_url(tf, workflow_id))


def _report_uri(tf: TerraformOutputs, execution_id: str) -> str:
    """Returns the GCS URI of the ingestion report for `execution_id`.

    Raises:
      click.ClickException: If the Terraform outputs lack the bucket or the
        artifacts path, as in a state from before these outputs existed.
    """
    if not tf.storage_artifacts_bucket_name or not tf.ingestion_artifacts_path:
        raise click.ClickException(
            "Terraform outputs 'storage_artifacts_bucket_name' and "
            "'ingestion_artifacts_path' are needed to find the ingestion report."
        )
    return report_lib.report_uri(
        tf.storage_artifacts_bucket_name, tf.ingestion_artifacts_path, execution_id
    )


def _wait_for_schema_verification(
    client: IngestionJobClient,
    exec_id: str,
    execution_url: str,
    *,
    timeout: float | None = None,
    interval: float | None = None,
) -> None:
    """Polls workflow startup until `verify_schema` passes or fails.

    Uses the Workflows Executions full view to inspect `status.currentSteps` so
    schema errors surface directly in the terminal even without `--wait`.
    """
    resolved_timeout = _SCHEMA_VERIFY_TIMEOUT_SECONDS if timeout is None else timeout
    resolved_interval = (
        _SCHEMA_VERIFY_POLL_INTERVAL_SECONDS if interval is None else interval
    )
    click.secho("Verifying database schema...", fg="bright_black")
    deadline = time.monotonic() + resolved_timeout
    while True:
        execution = client.get_workflow_execution(exec_id, full_view=True)
        state = str(execution.get("state", "STATE_UNSPECIFIED"))
        if state == "FAILED":
            detail = (
                format_workflow_error(execution)
                or "Workflow failed during startup schema verification."
            )
            raise click.ClickException(
                f"{detail}\nExecution console link: {execution_url}"
            )
        if state == "CANCELLED":
            raise click.ClickException(
                f"Ingestion workflow was cancelled during startup.\nExecution console link: {execution_url}"
            )
        if state == "SUCCEEDED":
            return

        status = execution.get("status")
        current_steps = status.get("currentSteps") if isinstance(status, dict) else None
        step_names = [
            step["step"]
            for step in (current_steps or [])
            if isinstance(step, dict) and step.get("step")
        ]
        if step_names and any(step not in _STARTUP_VERIFY_STEPS for step in step_names):
            return

        if time.monotonic() >= deadline:
            click.secho(
                "Warning: Timed out waiting for startup schema verification. "
                f"Monitor execution at: {execution_url}",
                fg="yellow",
            )
            return
        time.sleep(resolved_interval)


def _wait_for_and_print_report(
    ctx: click.Context,
    tf: TerraformOutputs,
    client: IngestionJobClient,
    exec_id: str,
) -> None:
    """Waits for the run's ingestion report in GCS and prints it.

    The preprocessor writes the report when preprocessing ends, before a normal
    ingestion finishes loading. The execution state stops the wait early if the
    run ends without a report.
    """
    uri = _report_uri(tf, exec_id)
    click.secho(f"Waiting for the ingestion report at {uri}...", fg="bright_black")
    last_execution: dict = {}

    def _poll_state() -> str:
        last_execution.clear()
        last_execution.update(client.get_workflow_execution(exec_id))
        return str(last_execution.get("state", "STATE_UNSPECIFIED"))

    found = report_lib.wait_for_report(
        uri,
        _poll_state,
        get_error=lambda: format_workflow_error(last_execution),
        project_id=tf.project_id,
    )
    _print_report(ctx, found, uri, _execution_url(tf, exec_id))


def _execution_url(tf: TerraformOutputs, exec_id: str) -> str:
    """Returns the Cloud console link to a workflow execution."""
    workflow = tf.ingestion_workflow_name.rsplit("/", 1)[-1]
    return (
        f"https://console.cloud.google.com/workflows/workflow/{tf.region}/"
        f"{workflow}/execution/{exec_id}/summary?project={tf.project_id}"
    )


def _print_report(
    ctx: click.Context, found: dict, uri: str, execution_url: str
) -> None:
    """Prints the report; exits with status 1 if the preprocessor failed."""
    report_lib.print_report(found, Console(), execution_url)
    click.secho(f"Full report: {uri}", fg="bright_black")
    if found.get("run", {}).get("status") == "FAILURE":
        ctx.exit(1)


@ingest.command(name="show-config")
@click.pass_context
def show_config(ctx: click.Context) -> None:
    """Print the ingestion job configuration from Terraform outputs."""
    click.secho("Datacommons Admin Ingest Show-Config", fg="cyan", bold=True)
    click.secho(
        "Fetching ingestion configuration from Terraform outputs...",
        fg="bright_black",
    )

    state_params = ctx.obj or {}
    tf = get_terraform_outputs(
        project_id=state_params.get("project_id"),
        instance_name=state_params.get("instance_name"),
        tf_state_location=state_params.get("tf_state_location"),
    )

    # Names match the env vars the workflow passes to the preprocessing job.
    config = {
        "PROJECT_ID": tf.project_id,
        "REGION": tf.region,
        "GCP_SPANNER_INSTANCE_ID": tf.spanner_instance_id,
        "GCP_SPANNER_DATABASE_NAME": tf.spanner_database_id,
        "GCS_BUCKET": tf.storage_artifacts_bucket_name,
    }

    click.secho("\nCurrent ingestion job configuration:", fg="cyan", bold=True)
    for name, val in config.items():
        click.secho(f"  {name}: ", fg="bright_black", nl=False)
        click.secho(val or "[UNSET]", fg="green")
