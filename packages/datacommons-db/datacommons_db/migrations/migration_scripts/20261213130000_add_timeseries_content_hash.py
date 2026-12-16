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

from datacommons_db.clients.spanner_client import ExecutionStatus, SpannerClient
from datacommons_db.migrations.base import SchemaMigration

_ADD_CONTENT_HASH_COLUMN_DDL = (
    "ALTER TABLE TimeSeries ADD COLUMN content_hash BYTES(16)"
)
_ADD_MAX_DATE_COLUMN_DDL = "ALTER TABLE TimeSeries ADD COLUMN max_date STRING(32)"
_CREATE_COVERING_INDEX_DDL = """
CREATE INDEX TimeSeriesByProvenanceWithHash ON TimeSeries(provenance)
STORING (content_hash, max_date)
OPTIONS (columnar_policy = 'enabled')
""".strip()


class Migration(SchemaMigration):
    description: str = (
        "Add content_hash and max_date to TimeSeries with covering provenance index"
    )
    creation_timestamp: str = "2026-12-13T13:00:00Z"

    def upgrade(self, spanner_client: SpannerClient) -> None:
        """Adds incremental-diff columns and covering index to TimeSeries.

        Args:
            spanner_client: SpannerClient instance to execute DDL / DML.

        Raises:
            RuntimeError: If DDL execution fails.
        """
        result = spanner_client.execute_ddl(
            [
                _ADD_CONTENT_HASH_COLUMN_DDL,
                _ADD_MAX_DATE_COLUMN_DDL,
                _CREATE_COVERING_INDEX_DDL,
            ]
        )
        if result.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(
                f"Failed to add TimeSeries incremental columns/index: {result.error_message}"
            )
