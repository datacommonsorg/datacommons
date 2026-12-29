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

# Unit tests for the postprocessing_job module (infra/dcp/modules/ingestion/postprocessing_job/main.tf).
#
#   - Run 1 (`default_configuration`) checks the Spanner environment and IAM roles without Data Boost.
#   - Run 2 (`data_boost`) checks the extra role that Data Boost reads need.

mock_provider "google" {}

variables {
  project_id                     = "test-project"
  instance_name                  = ""
  region                         = "us-central1"
  stateless_deletion_protection  = false
  image                          = "gcr.io/test/aggregation-helper:latest"
  cpu                            = "2"
  memory                         = "8Gi"
  timeout                        = "3600s"
  enable_bigquery_postprocessing = true
  enable_spanner_embeddings      = false
  env_vars                       = []
  spanner_config = {
    project_id                 = "test-spanner-project"
    instance_id                = "test-spanner-instance"
    database_id                = "test-spanner-db"
    enable_bigquery_connection = true
    bigquery_connection_id     = "projects/test-project/locations/us-central1/connections/spanner"
  }
}

run "default_configuration" {
  command = plan

  assert {
    condition = {
      for e in google_cloud_run_v2_job.dc_postprocessing_job.template[0].template[0].containers[0].env :
      e.name => e.value
      if startswith(e.name, "SPANNER_")
      } == {
      SPANNER_PROJECT_ID        = "test-spanner-project"
      SPANNER_INSTANCE_ID       = "test-spanner-instance"
      SPANNER_DATABASE_ID       = "test-spanner-db"
      SPANNER_GRAPH_DATABASE_ID = "test-spanner-db"
    }
    error_message = "The job must read Spanner from spanner_config.project_id"
  }

  # Spanner roles go on the project that holds the database. BigQuery roles stay on the deployment's project.
  assert {
    condition = (
      google_spanner_database_iam_member.postprocessing_spanner_user.project == "test-spanner-project" &&
      google_spanner_instance_iam_member.postprocessing_spanner_instance_viewer[0].project == "test-spanner-project" &&
      google_project_iam_member.postprocessing_bq_job_user[0].project == "test-project"
    )
    error_message = "Spanner and BigQuery roles must be granted on the right projects"
  }

  assert {
    condition     = length(google_spanner_database_iam_member.postprocessing_spanner_data_boost) == 0
    error_message = "The Data Boost role must not be granted unless Data Boost is on"
  }
}

run "data_boost" {
  command = plan

  variables {
    spanner_config = {
      project_id                 = "test-spanner-project"
      instance_id                = "test-spanner-instance"
      database_id                = "test-spanner-db"
      enable_bigquery_connection = true
      bigquery_connection_id     = "projects/test-project/locations/us-central1/connections/spanner"
      enable_data_boost          = true
    }
  }

  assert {
    condition = (
      google_spanner_database_iam_member.postprocessing_spanner_data_boost[0].role == "roles/spanner.databaseReaderWithDataBoost" &&
      google_spanner_database_iam_member.postprocessing_spanner_data_boost[0].project == "test-spanner-project"
    )
    error_message = "Data Boost reads need roles/spanner.databaseReaderWithDataBoost on the database"
  }
}
