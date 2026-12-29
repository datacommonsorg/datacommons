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

"""Starts migration tracking on a database whose schema was changed by hand.

Such a database already has some of the changes our migrations make, so running
migrate-db on it would fail partway or make the same change twice. This looks at the
live schema to find which changes are already there, records those as applied, and runs
the rest.
"""

from collections.abc import Callable
from dataclasses import dataclass

from datacommons_db.clients import ExecutionStatus, SpannerClient
from datacommons_db.migrations import MigrationRunner
from datacommons_db.migrations.base import SchemaMigration

# The same owner name migrate-db uses, so the two can't run together and migrate-db's
# "lock is busy" message also explains how to clear a lock that this left behind.
LOCK_OWNER = "schema-migration"

BOOTSTRAP_MIGRATION = "2026-08-17T00:00:00Z"

_REQUIRED_TABLES = ("Node", "Edge", "IngestionLock")
_EMBEDDING_MODEL_PATH = "/publishers/google/models/text-embedding-005"
_LINKED_EDGE_COLUMNS = ("predicate", "ancestor", "child_type", "child", "provenance")


class AdoptionError(RuntimeError):
    """The database can't be adopted as it is."""


@dataclass(frozen=True)
class AdoptionPlan:
    """What adopting a database would do.

    Attributes:
        create_tracking_table: Whether the SchemaMigrations table has to be created.
        to_record: Migrations whose change is already in the database.
        to_run: Migrations whose change is missing.
    """

    create_tracking_table: bool
    to_record: tuple[SchemaMigration, ...]
    to_run: tuple[SchemaMigration, ...]

    @property
    def is_empty(self) -> bool:
        """True if there's nothing left to do."""
        return not (self.create_tracking_table or self.to_record or self.to_run)


def _query(client: SpannerClient, sql: str) -> list:
    """Runs a query. Raises on failure, so an error never looks like a missing object."""
    result = client.execute_query(sql)
    if result.status != ExecutionStatus.SUCCESS:
        raise AdoptionError(f"Couldn't read the schema: {result.error_message}")
    return result.rows


def _property_graph_has_timestamp(client: SpannerClient) -> bool:
    rows = _query(
        client,
        "SELECT STRPOS(TO_JSON_STRING(property_graph_metadata_json), 'last_update_timestamp') "
        "FROM information_schema.property_graphs WHERE property_graph_name = 'DCGraph'",
    )
    return bool(rows and rows[0][0] > 0)


def _has_edge_object_foreign_key(client: SpannerClient) -> bool:
    """Matches on the columns, because a key added by hand can have any name."""
    rows = _query(
        client,
        "SELECT tc.constraint_name, tc.enforced "
        "FROM information_schema.table_constraints AS tc "
        "JOIN information_schema.key_column_usage AS k USING (constraint_name) "
        "JOIN information_schema.constraint_column_usage AS c USING (constraint_name) "
        "WHERE tc.constraint_type = 'FOREIGN KEY' "
        "AND k.table_name = 'Edge' AND k.column_name = 'object_id' "
        "AND c.table_name = 'Node' AND c.column_name = 'subject_id'",
    )
    if not rows:
        return False
    if all(enforced == "YES" for _, enforced in rows):
        raise AdoptionError(
            f"Foreign key '{rows[0][0]}' on Edge.object_id is enforced. "
            "The migration adds one that isn't. Fix this by hand first."
        )
    return True


def _has_embedding_model(client: SpannerClient) -> bool:
    models = _query(
        client,
        "SELECT model_name FROM information_schema.models "
        "WHERE model_name = 'NodeEmbeddingModel'",
    )
    if not models:
        return False
    endpoints = _query(
        client,
        "SELECT option_value FROM information_schema.model_options "
        "WHERE model_name = 'NodeEmbeddingModel' AND option_name = 'endpoint'",
    )
    endpoint = str(endpoints[0][0]) if endpoints else ""
    if not endpoint.endswith(_EMBEDDING_MODEL_PATH):
        raise AdoptionError(
            f"NodeEmbeddingModel uses endpoint '{endpoint}', but the migration expects one "
            f"that ends in '{_EMBEDDING_MODEL_PATH}'. Fix this by hand first."
        )
    return True


def _has_linked_edge_table(client: SpannerClient) -> bool:
    columns = _query(
        client,
        "SELECT column_name, spanner_type, is_nullable FROM information_schema.columns "
        "WHERE table_name = 'LinkedEdge' ORDER BY ordinal_position",
    )
    if not columns:
        return False
    keys = _query(
        client,
        "SELECT column_name FROM information_schema.index_columns "
        "WHERE table_name = 'LinkedEdge' AND index_type = 'PRIMARY_KEY' "
        "ORDER BY ordinal_position",
    )
    expected_columns = [(name, "STRING(1024)", "NO") for name in _LINKED_EDGE_COLUMNS]
    if [tuple(row) for row in columns] != expected_columns or [
        row[0] for row in keys
    ] != list(_LINKED_EDGE_COLUMNS):
        raise AdoptionError(
            "The LinkedEdge table exists, but its columns or primary key don't match the "
            "migration. Fix this by hand first."
        )
    return True


# One check per migration that a database could already have from a manual change. A
# migration that isn't listed here gets run.
CHECKS: dict[str, Callable[[SpannerClient], bool]] = {
    "2026-08-25T19:32:23Z": _property_graph_has_timestamp,
    "2026-08-25T21:22:44Z": _has_edge_object_foreign_key,
    "2026-09-01T00:00:00Z": _has_embedding_model,
    "2026-09-14T19:53:25Z": _has_linked_edge_table,
}


def build_plan(runner: MigrationRunner) -> AdoptionPlan:
    """Compares the live schema with our migrations. Doesn't change anything.

    Args:
        runner: Runner for the database to adopt.

    Returns:
        The changes needed to start tracking migrations on the database.

    Raises:
        AdoptionError: If the schema can't be read, or it has a change that doesn't match
            the migration for it.
    """
    client = runner.spanner_client
    tables = {
        row[0]
        for row in _query(
            client,
            "SELECT table_name FROM information_schema.tables WHERE table_schema = ''",
        )
    }
    missing = [table for table in _REQUIRED_TABLES if table not in tables]
    if missing:
        raise AdoptionError(
            f"The database has no {', '.join(missing)} table. "
            "To set up an empty database, use 'datacommons admin init-db'."
        )

    to_record: list[SchemaMigration] = []
    to_run: list[SchemaMigration] = []
    create_tracking_table = False
    for migration in runner.get_pending_migrations():
        if migration.creation_timestamp == BOOTSTRAP_MIGRATION:
            create_tracking_table = True
            continue
        check = CHECKS.get(migration.creation_timestamp)
        if check and check(client):
            to_record.append(migration)
        else:
            to_run.append(migration)
    return AdoptionPlan(create_tracking_table, tuple(to_record), tuple(to_run))


def _timestamps(migrations: tuple[SchemaMigration, ...]) -> list[str]:
    return [m.creation_timestamp for m in migrations]


def apply_plan(
    runner: MigrationRunner,
    plan: AdoptionPlan,
    on_progress: Callable[[str], None],
) -> None:
    """Carries out a plan while holding the ingestion lock.

    It's safe to run again after a failure. Migrations that were already recorded are
    skipped.

    Args:
        runner: Runner for the database to adopt.
        plan: The plan the user approved.
        on_progress: Called with a message after each step.

    Raises:
        AdoptionError: If the lock is busy, or the schema changed after the plan was made.
        RuntimeError: If a migration or a write fails.
    """
    client = runner.spanner_client
    if not client.acquire_lock(workflow_id=LOCK_OWNER):
        lock = client.get_lock_state()
        raise AdoptionError(
            f"The ingestion lock is held by '{lock.owner}'. "
            "Nothing was changed. Try again when no load is running."
        )
    try:
        current = build_plan(runner)
        if (
            current.create_tracking_table != plan.create_tracking_table
            or _timestamps(current.to_record) != _timestamps(plan.to_record)
            or _timestamps(current.to_run) != _timestamps(plan.to_run)
        ):
            raise AdoptionError(
                "The schema changed after the plan was made. Nothing was changed. "
                "Run this again to see the new plan."
            )

        if current.create_tracking_table:
            bootstrap = next(
                m
                for m in runner.migrations
                if m.creation_timestamp == BOOTSTRAP_MIGRATION
            )
            runner.apply_migration(bootstrap)
            on_progress("Created the SchemaMigrations table")
        for migration in current.to_record:
            runner.record_applied_migration(
                creation_timestamp=migration.creation_timestamp,
                description=migration.description,
            )
            on_progress(f"Recorded {migration.creation_timestamp}")
        for migration in current.to_run:
            runner.apply_migration(migration)
            on_progress(f"Ran {migration.creation_timestamp}")
    finally:
        client.release_lock(workflow_id=LOCK_OWNER)
