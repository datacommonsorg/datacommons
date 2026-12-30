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

# Unit tests for the workflow module (infra/dcp/modules/ingestion/workflow/main.tf).
#
# These check values that Terraform renders into workflow.yaml. The workflow logic itself isn't run.
#
#   - Run 1 (`default_configuration`) checks the settings DCP deployments use.
#   - Run 2 (`internal_settings`) checks that each internal setting reaches the workflow.
#   - Run 3 (`unsupported_provenance_prefix`) checks that other prefixes are rejected.

mock_provider "google" {}

variables {
  deploy                               = true
  project_id                           = "test-project"
  instance_name                        = ""
  region                               = "us-central1"
  stateless_deletion_protection        = false
  lock_acquisition_timeout             = 82800
  ingestion_helper_url                 = "https://helper.example.com"
  dataflow_service_account_email       = "dataflow@test-project.iam.gserviceaccount.com"
  enable_bigquery_postprocessing       = true
  enable_embeddings_generation         = false
  artifacts_bucket_name                = "test-bucket"
  ingestion_artifacts_path             = "ingestion/internal"
  ingestion_input_path                 = "ingestion/input"
  ingestion_dataflow_template_gcs_path = "gs://test-templates/ingestion.json"
  rollback_dataflow_template_gcs_path  = "gs://test-templates/rollback.json"
  dataflow_num_workers                 = 4
  dataflow_max_workers                 = 20
  dataflow_worker_machine_type         = "n2-standard-4"
  postprocessing_job_name              = "test-postprocessing-job"
  postprocessing_job_timeout           = "21600s"
  preprocessing_config = {
    image                     = "gcr.io/test/preprocessor:latest"
    cpu                       = "4"
    memory                    = "16Gi"
    timeout                   = "3600s"
    service_account_email     = "preprocessor@test-project.iam.gserviceaccount.com"
    dc_api_key_secret_version = "projects/test-project/secrets/dc-api-key/versions/latest"
  }
}

run "default_configuration" {
  command = plan

  assert {
    condition = (
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "isBaseDc: 'false'") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "forceCombineNodes: 'true'") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "not false") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "\"--no-is_base_dc\"") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "\"--generate_topic_list_edges\"") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "--config_path=aggregation/configs/common.yaml")
    )
    error_message = "DCP deployments must load and aggregate with DCP settings, and refuse expanded input"
  }

  # The connector must wait longer than the job is allowed to run. Its own default is 30 minutes.
  assert {
    condition     = strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "timeout: 22200")
    error_message = "The postprocessing connector timeout must be the job timeout plus 10 minutes"
  }

  assert {
    condition     = strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "max_retries: 690")
    error_message = "The lock must be retried every 120 seconds for lock_acquisition_timeout"
  }

  assert {
    condition     = can(yamldecode(google_workflows_workflow.ingestion_orchestrator[0].source_contents))
    error_message = "The rendered workflow must be valid YAML"
  }
}

# These are the values base Data Commons uses.
run "internal_settings" {
  command = plan

  variables {
    allow_expanded_input       = true
    provenance_prefix          = "dc/base/"
    generate_topic_list_edges  = false
    force_combine_nodes        = false
    aggregation_config_path    = "aggregation/configs/base_dc/common.yaml"
    postprocessing_job_timeout = "43200s"
    lock_acquisition_timeout   = 172800
  }

  assert {
    condition = (
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "isBaseDc: 'true'") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "forceCombineNodes: 'false'") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "not true") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "\"--is_base_dc\"") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "\"--no-generate_topic_list_edges\"") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "--config_path=aggregation/configs/base_dc/common.yaml") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "timeout: 43800") &&
      strcontains(google_workflows_workflow.ingestion_orchestrator[0].source_contents, "max_retries: 1440")
    )
    error_message = "Internal settings must reach the load, the aggregation job and the lock"
  }
}

run "unsupported_provenance_prefix" {
  command = plan

  variables {
    provenance_prefix = "my/prefix/"
  }

  expect_failures = [var.provenance_prefix]
}
