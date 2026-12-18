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

import dataclasses
from dataclasses import dataclass
from typing import Any

import click


# frozen=True ensures parsed deployment outputs cannot be mutated accidentally across CLI commands or helpers.
@dataclass(frozen=True)
class TerraformOutputs:
    """Strongly typed, validated deployment outputs matching infra/dcp/outputs.tf.

    Rule for Required vs. Optional Attributes:
      - Required fields (no default): Must correspond to unconditional Terraform outputs
        in infra/dcp/outputs.tf that are guaranteed to be non-null in every deployment.
      - Optional fields (with default None): Must correspond to conditional Terraform
        outputs in infra/dcp/modules/stack/outputs.tf whose HCL expressions can evaluate
        to null when a feature/module is disabled (e.g., var.spanner_config.enable ? ... : null).
    """

    # Unconditional outputs (always present in every deployment)
    project_id: str
    region: str
    ingestion_service_url: str
    ingestion_workflow_name: str
    ingestion_workflow_service_account_email: str

    # Conditional outputs (can evaluate to null in HCL when feature is disabled)
    spanner_instance_id: str | None = None
    spanner_database_id: str | None = None
    # Never null in HCL, but optional because only show-config reads it. A state
    # without it shouldn't break the other commands.
    storage_artifacts_bucket_name: str | None = None
    # Optional for the same reason: only the ingestion report commands read it.
    ingestion_artifacts_path: str | None = None
    # Version and artifact outputs (optional for backwards compatibility with older states).
    dcp_version: str | None = None
    datacommons_services_image: str | None = None
    ingestion_helper_image: str | None = None
    ingestion_preprocessing_image: str | None = None
    ingestion_postprocessing_image: str | None = None
    ingestion_dataflow_template_gcs_path: str | None = None

    @classmethod
    def from_state_outputs(cls, raw_outputs: dict[str, Any]) -> "TerraformOutputs":
        """Extracts scalar values from Terraform's JSON output objects, strips whitespace, and validates fields."""
        parsed_fields: dict[str, Any] = {}

        for field_def in dataclasses.fields(cls):
            key = field_def.name
            entry = raw_outputs.get(key)
            # Terraform JSON format represents each output as {"value": <val>, "type": ..., "sensitive": ...}.
            # Support both standard Terraform output objects and flat key-value test dictionaries.
            val = (
                entry.get("value")
                if isinstance(entry, dict) and "value" in entry
                else entry
            )

            if isinstance(val, str):
                val = val.strip()

            if val is None or val == "":
                if field_def.default is not dataclasses.MISSING:
                    parsed_fields[key] = field_def.default
                else:
                    raise click.ClickException(
                        f"Required Terraform output '{key}' is missing or empty in deployment state."
                    )
            else:
                parsed_fields[key] = str(val)

        return cls(**parsed_fields)
