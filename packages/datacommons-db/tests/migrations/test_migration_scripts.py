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

"""CI validation tests for all migration scripts in the codebase.

These tests validate that all migration files in `datacommons_db.migrations.migration_scripts`
are discoverable, follow the timestamp naming convention, have unique and valid UTC ISO-8601
creation timestamps matching their filename prefixes, and define valid migration methods.
Any malformed migration script submitted in a PR will fail these tests and block merge in CI.
"""

import ast
import datetime
import importlib
import inspect
import re
from pathlib import Path
from unittest.mock import MagicMock

import datacommons_db.migrations.migration_scripts
import pytest
from datacommons_db.clients.spanner_client import (
    DdlResult,
    ExecutionStatus,
    QueryResult,
    SpannerClient,
)
from datacommons_db.migrations import MigrationRunner
from datacommons_db.schema.loader import load_baseline_statements

try:
    from datacommons_devtools.migrations.snapshot import (
        generate_engine_schema_snapshot_sql,
    )
except ImportError:
    generate_engine_schema_snapshot_sql = None  # type: ignore[assignment]

FILENAME_PATTERN = re.compile(r"^(\d{14})_[a-z0-9_]+\.py$")
ISO_8601_UTC_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def test_all_migration_script_files_are_discoverable():
    """Verify that every migration script file on disk in migration_scripts/ is discoverable.

    Ensures that no migration files are accidentally skipped by MigrationRunner.discover_migrations()
    due to missing SchemaMigration inheritance, abstract class definitions, or import issues.
    """
    scripts_dir = Path(datacommons_db.migrations.migration_scripts.__file__).parent
    script_files = [
        f
        for f in scripts_dir.glob("*.py")
        if not f.name.startswith("_") and f.name != "__init__.py"
    ]

    discovered = MigrationRunner.discover_migrations()
    assert len(discovered) == len(script_files), (
        f"Found {len(script_files)} migration files on disk but discover_migrations() found {len(discovered)}. "
        "Ensure all migration files contain a concrete SchemaMigration subclass."
    )


def test_migration_scripts_filename_convention():
    """Verify that migration script filenames match YYYYMMDDHHMMSS_<description>.py format."""
    scripts_dir = Path(datacommons_db.migrations.migration_scripts.__file__).parent

    for file_path in scripts_dir.glob("*.py"):
        if file_path.name.startswith("_") or file_path.name == "__init__.py":
            continue

        match = FILENAME_PATTERN.match(file_path.name)
        assert match is not None, (
            f"Migration script '{file_path.name}' does not follow naming convention "
            f"'YYYYMMDDHHMMSS_<description>.py' (e.g. 20260817000000_bootstrap.py)"
        )


def test_migration_creation_timestamps_are_valid_and_match_filename():
    """Verify that creation_timestamp is valid ISO-8601 UTC and matches the filename prefix."""
    discovered = MigrationRunner.discover_migrations()
    assert discovered, (
        "No migration scripts found. Expected at least 1 migration script."
    )

    for migration in discovered:
        # 1. Format check
        ts_str = migration.creation_timestamp
        assert isinstance(ts_str, str), (
            f"Migration {migration.__class__.__name__} creation_timestamp must be a string, "
            f"found {type(ts_str).__name__}"
        )
        assert ISO_8601_UTC_PATTERN.match(ts_str), (
            f"Migration {migration.__class__.__name__} creation_timestamp '{ts_str}' "
            "must be UTC ISO-8601 formatted as 'YYYY-MM-DDTHH:MM:SSZ'"
        )

        # 2. Parse calendar date/time
        dt = datetime.datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.UTC
        )

        # 3. Filename prefix sync
        module_file = Path(inspect.getfile(migration.__class__)).name
        expected_prefix = dt.strftime("%Y%m%d%H%M%S")
        assert module_file.startswith(expected_prefix), (
            f"Migration {migration.__class__.__name__} timestamp '{ts_str}' does not match "
            f"file prefix '{module_file}'. Expected file to start with '{expected_prefix}_'."
        )


def test_migration_timestamps_are_unique():
    """Verify that all migration creation_timestamps in the repository are strictly unique."""
    discovered = MigrationRunner.discover_migrations()
    assert discovered, (
        "No migration scripts found. Expected at least 1 migration script."
    )

    timestamps = [m.creation_timestamp for m in discovered]
    unique_timestamps = set(timestamps)

    assert len(timestamps) == len(unique_timestamps), (
        f"Duplicate migration timestamps detected in repository: {timestamps}"
    )


def test_migration_scripts_have_non_empty_descriptions():
    """Verify that all migration scripts define a non-empty description."""
    discovered = MigrationRunner.discover_migrations()
    for migration in discovered:
        assert isinstance(migration.description, str), (
            f"Migration {migration.__class__.__name__} description must be a string"
        )
        assert len(migration.description.strip()) > 0, (
            f"Migration {migration.__class__.__name__} must have a non-empty description"
        )


def test_migration_upgrade_signature():
    """Verify that each migration implements callable 'upgrade'."""
    discovered = MigrationRunner.discover_migrations()
    for migration in discovered:
        assert hasattr(migration, "upgrade"), (
            f"Migration {migration.__class__.__name__} must have 'upgrade' attribute"
        )
        assert callable(migration.upgrade), (
            f"Migration {migration.__class__.__name__} 'upgrade' attribute must be callable"
        )


def test_all_migration_scripts_valid_ast_structure():
    """Statically verifies that all migration script files parse as valid AST and define required elements."""
    scripts_dir = Path(datacommons_db.migrations.migration_scripts.__file__).parent
    script_files = [
        f
        for f in scripts_dir.glob("*.py")
        if not f.name.startswith("_") and f.name != "__init__.py"
    ]

    for script_file in script_files:
        content = script_file.read_text(encoding="utf-8")
        tree = ast.parse(content, filename=str(script_file))
        assert tree is not None, f"Failed to parse AST for {script_file.name}"

        # Find the SchemaMigration subclass definition
        migration_classes = [
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef)
            and any(
                (isinstance(base, ast.Name) and base.id == "SchemaMigration")
                or (isinstance(base, ast.Attribute) and base.attr == "SchemaMigration")
                for base in node.bases
            )
        ]
        assert len(migration_classes) == 1, (
            f"{script_file.name} must define exactly one 'SchemaMigration' subclass"
        )

        mig_class = migration_classes[0]
        method_names = {
            node.name for node in mig_class.body if isinstance(node, ast.FunctionDef)
        }
        assert "upgrade" in method_names, (
            f"{script_file.name} class {mig_class.name} must define an 'upgrade' method"
        )


def test_bootstrap_migration_upgrade_fresh_database() -> None:
    """Verifies that the bootstrap migration initializes SchemaMigrations table on fresh DB."""
    bootstrap_mod = importlib.import_module(
        "datacommons_db.migrations.migration_scripts.20260817000000_bootstrap"
    )
    migration = bootstrap_mod.Migration()
    mock_client = MagicMock(spec=SpannerClient)
    mock_client.table_exists.return_value = False
    mock_client.execute_ddl.return_value = DdlResult(status=ExecutionStatus.SUCCESS)

    migration.upgrade(mock_client)

    mock_client.table_exists.assert_called_once_with("SchemaMigrations")
    mock_client.execute_ddl.assert_called_once()
    assert "CREATE TABLE SchemaMigrations" in mock_client.execute_ddl.call_args[0][0][0]


def test_bootstrap_migration_upgrade_already_initialized() -> None:
    """Verifies that the bootstrap migration skips existing SchemaMigrations table."""
    bootstrap_mod = importlib.import_module(
        "datacommons_db.migrations.migration_scripts.20260817000000_bootstrap"
    )
    migration = bootstrap_mod.Migration()

    mock_client = MagicMock(spec=SpannerClient)
    mock_client.table_exists.return_value = True

    migration.upgrade(mock_client)

    mock_client.table_exists.assert_called_once_with("SchemaMigrations")
    mock_client.execute_ddl.assert_not_called()


def test_bootstrap_migration_ddl_failure_raises() -> None:
    """Verifies that bootstrap migration raises RuntimeError if SchemaMigrations creation fails."""
    bootstrap_mod = importlib.import_module(
        "datacommons_db.migrations.migration_scripts.20260817000000_bootstrap"
    )
    migration = bootstrap_mod.Migration()

    mock_client = MagicMock(spec=SpannerClient)
    mock_client.table_exists.return_value = False
    mock_client.execute_ddl.return_value = DdlResult(
        status=ExecutionStatus.ERROR, error_message="DDL failed"
    )

    with pytest.raises(RuntimeError, match="Failed to create SchemaMigrations table"):
        migration.upgrade(mock_client)


def _node_types_migration_client(
    *, index_exists: bool, already_stored: bool, ddl_status: ExecutionStatus
) -> MagicMock:
    """Returns a client mock for the NodeEmbeddingIndex node_types migration."""
    mock_client = MagicMock(spec=SpannerClient)
    mock_client.execute_query.side_effect = [
        QueryResult(status=ExecutionStatus.SUCCESS, rows=[[1]] if index_exists else []),
        QueryResult(
            status=ExecutionStatus.SUCCESS, rows=[[1]] if already_stored else []
        ),
    ]
    mock_client.execute_ddl.return_value = DdlResult(
        status=ddl_status, error_message="DDL failed"
    )
    return mock_client


@pytest.mark.parametrize(
    ("index_exists", "already_stored", "ddl_status", "error", "ddl_called"),
    [
        (True, False, ExecutionStatus.SUCCESS, None, True),
        (True, True, ExecutionStatus.SUCCESS, None, False),
        (False, False, ExecutionStatus.SUCCESS, "does not exist", False),
        (True, False, ExecutionStatus.ERROR, "Failed to add node_types", True),
    ],
    ids=["adds", "already-stored", "index-missing", "ddl-fails"],
)
def test_node_types_migration_upgrade(
    index_exists: bool,
    already_stored: bool,
    ddl_status: ExecutionStatus,
    error: str | None,
    ddl_called: bool,
) -> None:
    """Verifies each branch of the NodeEmbeddingIndex node_types migration."""
    module = importlib.import_module(
        "datacommons_db.migrations.migration_scripts."
        "20261202144623_add_node_types_to_node_embedding_index"
    )
    mock_client = _node_types_migration_client(
        index_exists=index_exists, already_stored=already_stored, ddl_status=ddl_status
    )

    if error:
        with pytest.raises(RuntimeError, match=error):
            module.Migration().upgrade(mock_client)
    else:
        module.Migration().upgrade(mock_client)

    if ddl_called:
        mock_client.execute_ddl.assert_called_once_with(
            ["ALTER VECTOR INDEX NodeEmbeddingIndex ADD STORED COLUMN node_types"],
            timeout=module._BACKFILL_TIMEOUT_SECONDS,
        )
    else:
        mock_client.execute_ddl.assert_not_called()


def test_cumulative_schema_matches_snapshot_file() -> None:
    """Verifies that compiling baseline_schema.sql and all migrations matches schema_snapshot.sql.

    If this test fails in CI, a developer added or modified a schema migration script without
    updating the schema snapshot artifact. Run:
        uv run datacommons-devtools migrations update-snapshot
    and commit the resulting changes to 'packages/datacommons-db/tests/snapshots/schema_snapshot.sql'.
    """
    snapshot_path = (
        Path(__file__).resolve().parents[1] / "snapshots" / "schema_snapshot.sql"
    )

    assert snapshot_path.exists(), (
        f"Missing schema_snapshot.sql file at '{snapshot_path}'. "
        "Run 'uv run datacommons-devtools migrations update-snapshot' to generate it."
    )

    expected_snapshot = snapshot_path.read_text(encoding="utf-8").replace("\r\n", "\n")

    # If devtools is available, compile live schema via emulator (auto-starting if Docker is present)
    if generate_engine_schema_snapshot_sql:
        try:
            actual_compiled = generate_engine_schema_snapshot_sql(
                project_id="default", region="us-central1"
            ).replace("\r\n", "\n")
            assert actual_compiled == expected_snapshot, (
                "Schema drift detected! Live engine schema generated by baseline_schema.sql + migration scripts "
                f"does not match schema snapshot in '{snapshot_path.name}'.\n"
                "If you added or modified migration scripts, please update the snapshot file by running:\n"
                "    uv run datacommons-devtools migrations update-snapshot\n"
                "and commit the updated 'packages/datacommons-db/tests/snapshots/schema_snapshot.sql'."
            )
            return
        except ConnectionError:
            # Fallback if Docker daemon is not running or available in the environment
            pass

    # Static baseline schema verification fallback
    for stmt in load_baseline_statements(project_id="default", region="us-central1"):
        tbl_match = re.search(
            r"CREATE\s+(?:OR\s+REPLACE\s+)?TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_]+)",
            stmt,
            re.IGNORECASE,
        )
        if tbl_match:
            assert f"CREATE TABLE {tbl_match.group(1)}" in expected_snapshot
