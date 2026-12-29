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

# Unit tests for the spanner module (infra/dcp/modules/spanner/main.tf).
#
#   - Run 1 (`default_configuration`) creates an instance and database in the deployment's own project.
#   - Run 2 (`existing_database_in_another_project`) connects to a database it doesn't own.

mock_provider "google" {}

variables {
  project_id                   = "test-project"
  spanner_project_id           = "test-project"
  instance_name                = "dcp"
  region                       = "us-central1"
  create_instance              = true
  create_database              = true
  enable_bigquery_connection   = true
  create_bigquery_reservation  = false
  stateful_deletion_protection = true
}

run "default_configuration" {
  command = plan

  assert {
    condition = (
      google_spanner_instance.main[0].project == "test-project" &&
      google_spanner_database.database[0].project == "test-project"
    )
    error_message = "The instance and database must be created in spanner_project_id"
  }

  assert {
    condition     = google_bigquery_connection.spanner_connection[0].cloud_spanner[0].use_data_boost == false
    error_message = "Data Boost must be off unless it's requested"
  }
}

run "existing_database_in_another_project" {
  command = plan

  variables {
    spanner_project_id = "test-spanner-project"
    create_instance    = false
    create_database    = false
    instance_id        = "shared-instance"
    database_id        = "shared-db"
    enable_data_boost  = true
  }

  assert {
    condition     = length(google_spanner_instance.main) == 0 && length(google_spanner_database.database) == 0
    error_message = "No Spanner resources may be created when using an existing database"
  }

  assert {
    condition = (
      google_bigquery_connection.spanner_connection[0].cloud_spanner[0].database == "projects/test-spanner-project/instances/shared-instance/databases/shared-db" &&
      google_bigquery_connection.spanner_connection[0].cloud_spanner[0].use_data_boost == true
    )
    error_message = "The BigQuery connection must point at the database in spanner_project_id and use Data Boost"
  }
}
