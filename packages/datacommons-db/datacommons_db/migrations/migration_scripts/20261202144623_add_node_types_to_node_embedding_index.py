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

import logging

from datacommons_db.clients import ExecutionStatus, SpannerClient
from datacommons_db.migrations.base import SchemaMigration

logger = logging.getLogger(__name__)

# ALTER VECTOR INDEX backfills the index, which takes minutes on a large
# NodeEmbedding table, past the 900-second default wait in execute_ddl.
_BACKFILL_TIMEOUT_SECONDS = 6 * 60 * 60

_ADD_STORED_COLUMN_DDL = """
ALTER VECTOR INDEX NodeEmbeddingIndex ADD STORED COLUMN node_types
""".strip()

_INDEX_EXISTS_QUERY = """
SELECT 1 FROM information_schema.indexes
WHERE table_schema IN ('', 'public') AND index_name = 'NodeEmbeddingIndex' LIMIT 1
""".strip()

_STORED_COLUMN_QUERY = """
SELECT 1 FROM information_schema.index_columns
WHERE table_schema IN ('', 'public')
  AND index_name = 'NodeEmbeddingIndex'
  AND column_name = 'node_types'
  AND ordinal_position IS NULL
LIMIT 1
""".strip()


class Migration(SchemaMigration):
    description: str = (
        "Store node_types in NodeEmbeddingIndex so vector search can filter "
        "by node type inside the index scan"
    )
    creation_timestamp: str = "2026-12-02T14:46:23Z"

    def upgrade(self, spanner_client: SpannerClient) -> None:
        """Add node_types to NodeEmbeddingIndex unless the index already stores it."""
        index = spanner_client.execute_query(_INDEX_EXISTS_QUERY)
        if index.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(
                f"Failed to look up NodeEmbeddingIndex: {index.error_message}"
            )
        if not index.rows:
            raise RuntimeError("Vector index 'NodeEmbeddingIndex' does not exist.")

        stored = spanner_client.execute_query(_STORED_COLUMN_QUERY)
        if stored.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(
                f"Failed to inspect NodeEmbeddingIndex columns: {stored.error_message}"
            )
        if stored.rows:
            logger.info("NodeEmbeddingIndex already stores node_types; skipping.")
            return

        result = spanner_client.execute_ddl(
            [_ADD_STORED_COLUMN_DDL], timeout=_BACKFILL_TIMEOUT_SECONDS
        )
        if result.status != ExecutionStatus.SUCCESS:
            raise RuntimeError(
                f"Failed to add node_types to NodeEmbeddingIndex: {result.error_message}"
            )
