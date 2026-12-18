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
from enum import StrEnum

import click
import google.auth
from google.auth.transport.requests import AuthorizedSession


class IngestionMode(StrEnum):
    """How the ingestion workflow runs."""

    # Ingest the data into the database.
    INGEST = "INGEST"
    # Write nothing to the database, but produce an ingestion report.
    DRY_RUN = "DRY_RUN"


class IngestionJobClient:
    """Client for interacting with the Cloud Workflows API to manage CDC data ingestion."""

    def __init__(
        self,
        workflow_name: str | None = None,
        service_account_email: str | None = None,
        project_id: str | None = None,
        location: str | None = None,
    ) -> None:
        self.service_account_email = service_account_email
        self.project_id = project_id
        self.location = location
        base_credentials, _ = google.auth.default()

        need_project_and_location = workflow_name and not workflow_name.startswith(
            "projects/"
        )
        if need_project_and_location:
            if not project_id:
                raise click.ClickException(
                    "Project ID must be provided via Terraform outputs or as an argument."
                )
            if not location:
                raise click.ClickException(
                    "Location must be provided via Terraform outputs or as an argument."
                )

        if workflow_name:
            if not workflow_name.startswith("projects/"):
                self.full_workflow_name = f"projects/{project_id}/locations/{location}/workflows/{workflow_name}"
            else:
                self.full_workflow_name = workflow_name
        else:
            self.full_workflow_name = None

        if service_account_email:
            from google.auth import impersonated_credentials

            creds = impersonated_credentials.Credentials(
                source_credentials=base_credentials,
                target_principal=service_account_email,
                target_scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
        else:
            creds = base_credentials

        self.session = AuthorizedSession(creds)

    def start_workflow(
        self,
        imports: str | None = None,
        mode: IngestionMode = IngestionMode.INGEST,
        *,
        skip_version_check: bool = False,
    ) -> dict:
        """Starts an execution of the Cloud Workflow in the given `IngestionMode`."""
        if not self.full_workflow_name:
            raise click.ClickException(
                "Workflow name must be provided to start a workflow execution."
            )

        imports_list = []
        if imports:
            imports_list = [imp.strip() for imp in imports.split(",") if imp.strip()]

        # The workflow takes its argument as a JSON string.
        payload: dict[str, object] = {"imports": imports_list, "mode": mode.value}
        if skip_version_check:
            payload["skipVersionCheck"] = True
        argument = json.dumps(payload)
        url = f"https://workflowexecutions.googleapis.com/v1/{self.full_workflow_name}/executions"
        return self._request("POST", url, {"argument": argument})

    def get_workflow_execution(
        self, execution_id: str, *, full_view: bool = False
    ) -> dict:
        """Returns the Cloud Workflows Execution resource for `execution_id`."""
        url = f"https://workflowexecutions.googleapis.com/v1/{self.full_workflow_name}/executions/{execution_id}"
        if full_view:
            url = f"{url}?view=FULL"
        return self._request("GET", url)

    def get_workflow_execution_status(self, execution_id: str) -> str:
        """Returns the state of a workflow execution.

        One of ACTIVE, QUEUED, SUCCEEDED, FAILED, CANCELLED, UNAVAILABLE or
        STATE_UNSPECIFIED (the `state` field of the Workflows Execution resource).
        """
        return self.get_workflow_execution(execution_id)["state"]

    def _request(self, method: str, url: str, json_payload: dict | None = None) -> dict:
        """Calls a Workflows API and returns its JSON response."""
        try:
            response = self.session.request(method, url, json=json_payload, timeout=300)
        except Exception as e:  # noqa: BLE001
            msg = f"Network or authentication error connecting to Workflow Executions API at {url}: {e}"
            if self.service_account_email:
                msg += f"\nFailed to impersonate {self.service_account_email}. Please ensure your GCP user account has the 'Service Account Token Creator' (roles/iam.serviceAccountTokenCreator) IAM role."
            raise click.ClickException(msg) from e
        if response.status_code == 401:
            raise click.ClickException(
                f"HTTP 401 Unauthorized when calling Workflow Executions API at {url}.\n"
                "Your GCP credentials were rejected. Please verify your authentication.\n"
                "To re-authenticate, run:\n"
                "  gcloud auth application-default login"
            )

        if not response.ok:
            try:
                error_data = response.json()
                error_msg = (
                    error_data.get("message")
                    or error_data.get("error", {}).get("message")
                    or response.text
                )
            except (ValueError, AttributeError):
                error_msg = response.text

            raise click.ClickException(
                f"Workflow Executions API returned HTTP {response.status_code}: {error_msg}"
            )

        try:
            return response.json()
        except ValueError:
            return {"status": "success", "message": response.text}


def format_workflow_error(execution: dict) -> str | None:
    """Extracts a human-readable error message from a failed workflow execution."""
    error = execution.get("error")
    if not isinstance(error, dict):
        return None
    payload = str(error.get("payload") or "").strip()
    context = str(error.get("context") or "").strip()
    if payload and context and payload not in context:
        return f"{payload} ({context})"
    return payload or context or None
