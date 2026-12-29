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

"""Tests for 'datacommons-devtools migrations adopt'."""

import pytest
from click.testing import CliRunner, Result
from datacommons_db.clients import ExecutionStatus
from datacommons_db.clients.models import DdlResult, DmlResult, LockState, QueryResult
from datacommons_db.migrations import MigrationRunner
from datacommons_devtools.migrations import adopt
from datacommons_devtools.migrations.cli import cli

BOOTSTRAP = "2026-08-17T00:00:00Z"
GRAPH = "2026-08-25T19:32:23Z"
FOREIGN_KEY = "2026-08-25T21:22:44Z"
MODEL = "2026-09-01T00:00:00Z"
LINKED_EDGE = "2026-09-14T19:53:25Z"

LINKED_EDGE_COLUMNS = [
    [name, "STRING(1024)", "NO"]
    for name in ("predicate", "ancestor", "child_type", "child", "provenance")
]


class FakeSpanner:
    """Stands in for SpannerClient, with the schema base Data Commons has today."""

    project_id = "store"
    instance_id = "graph"
    database_id = "dc"
    region = "us-central1"
    is_emulator = False

    def __init__(self) -> None:
        self.tables = ["Node", "Edge", "IngestionLock", "LinkedEdge"]
        self.graph_position = 0
        self.foreign_keys = [["FKObject", "NO"]]
        self.models = [["NodeEmbeddingModel"]]
        self.endpoint = (
            "//aiplatform.googleapis.com/projects/store/locations/us-central1"
            "/publishers/google/models/text-embedding-005"
        )
        self.linked_edge_columns = LINKED_EDGE_COLUMNS
        self.linked_edge_key = [[column[0]] for column in LINKED_EDGE_COLUMNS]
        self.recorded: list[str] = []
        self.ddl: list[str] = []
        self.lock_owner: str | None = None
        self.on_lock = lambda: None
        self.fail_queries_with = ""

    def execute_query(
        self, query: str, params: dict | None = None, param_types: dict | None = None
    ) -> QueryResult:
        if self.fail_queries_with and self.fail_queries_with in query:
            return QueryResult(
                status=ExecutionStatus.ERROR, rows=[], error_message="denied"
            )
        answers = {
            "information_schema.property_graphs": [[self.graph_position]],
            "information_schema.table_constraints": self.foreign_keys,
            "information_schema.model_options": [[self.endpoint]],
            "information_schema.models": self.models,
            "information_schema.columns": self.linked_edge_columns,
            "information_schema.index_columns": self.linked_edge_key,
            "information_schema.tables": [[table] for table in self.tables],
            "FROM SchemaMigrations": [[ts] for ts in self.recorded],
        }
        rows = next(rows for source, rows in answers.items() if source in query)
        return QueryResult(status=ExecutionStatus.SUCCESS, rows=rows)

    def table_exists(self, table_name: str) -> bool:
        return table_name in self.tables

    def execute_ddl(self, ddl_statements: list[str]) -> DdlResult:
        assert self.lock_owner == adopt.LOCK_OWNER
        self.ddl.extend(ddl_statements)
        if "CREATE TABLE SchemaMigrations" in ddl_statements[0]:
            self.tables.append("SchemaMigrations")
        return DdlResult(status=ExecutionStatus.SUCCESS)

    def execute_dml(
        self, sql: str, params: dict | None = None, param_types: dict | None = None
    ) -> DmlResult:
        assert self.lock_owner == adopt.LOCK_OWNER
        assert "SchemaMigrations" in self.tables
        assert params
        self.recorded.append(params["creation_timestamp"])
        return DmlResult(status=ExecutionStatus.SUCCESS)

    def acquire_lock(self, workflow_id: str) -> bool:
        if self.lock_owner:
            return False
        self.lock_owner = workflow_id
        self.on_lock()
        return True

    def release_lock(self, workflow_id: str) -> bool:
        assert self.lock_owner == workflow_id
        self.lock_owner = None
        return True

    def get_lock_state(self) -> LockState:
        return LockState(exists=True, owner=self.lock_owner, acquired_at=None)


@pytest.fixture
def spanner(monkeypatch: pytest.MonkeyPatch) -> FakeSpanner:
    fake = FakeSpanner()
    monkeypatch.setattr(
        "datacommons_devtools.migrations.cli.SpannerClient", lambda *_, **__: fake
    )
    return fake


def _adopt(*args: str, user_input: str | None = None) -> Result:
    return CliRunner().invoke(
        cli,
        [
            "adopt",
            "--project-id=store",
            "--instance-id=graph",
            "--database-id=dc",
            *args,
        ],
        input=user_input,
    )


def test_every_check_belongs_to_a_migration() -> None:
    known = {m.creation_timestamp for m in MigrationRunner.discover_migrations()}
    assert {adopt.BOOTSTRAP_MIGRATION, *adopt.CHECKS} <= known


def test_shows_the_plan_without_changing_anything(spanner: FakeSpanner) -> None:
    result = _adopt()

    assert result.exit_code == 0
    record, run = result.output.split("Run, because")
    assert all(ts in record for ts in (FOREIGN_KEY, MODEL, LINKED_EDGE))
    assert GRAPH in run
    assert "Nothing was changed" in result.output
    assert spanner.ddl == []
    assert spanner.recorded == []


def test_records_what_exists_and_runs_the_rest(spanner: FakeSpanner) -> None:
    result = _adopt("--apply", "--yes")

    assert result.exit_code == 0, result.output
    assert sorted(spanner.recorded) == [
        BOOTSTRAP,
        GRAPH,
        FOREIGN_KEY,
        MODEL,
        LINKED_EDGE,
    ]
    assert len(spanner.ddl) == 2
    assert "CREATE TABLE SchemaMigrations" in spanner.ddl[0]
    assert "CREATE OR REPLACE PROPERTY GRAPH" in spanner.ddl[1]
    assert spanner.lock_owner is None


def test_running_again_does_nothing(spanner: FakeSpanner) -> None:
    _adopt("--apply", "--yes")
    spanner.ddl.clear()

    result = _adopt("--apply", "--yes")

    assert result.exit_code == 0
    assert "already tracked" in result.output
    assert spanner.ddl == []


def test_continues_after_a_partial_run(spanner: FakeSpanner) -> None:
    spanner.tables.append("SchemaMigrations")
    spanner.recorded = [BOOTSTRAP, FOREIGN_KEY]

    result = _adopt("--apply", "--yes")

    assert result.exit_code == 0, result.output
    assert spanner.recorded == [BOOTSTRAP, FOREIGN_KEY, MODEL, LINKED_EDGE, GRAPH]
    assert len(spanner.ddl) == 1


def test_missing_objects_are_run(spanner: FakeSpanner) -> None:
    spanner.foreign_keys = []
    spanner.models = []
    spanner.tables.remove("LinkedEdge")
    spanner.linked_edge_columns = []

    result = _adopt("--apply", "--yes")

    assert result.exit_code == 0, result.output
    assert len(spanner.ddl) == 5
    assert spanner.recorded == [BOOTSTRAP, GRAPH, FOREIGN_KEY, MODEL, LINKED_EDGE]


def test_does_nothing_while_a_load_holds_the_lock(spanner: FakeSpanner) -> None:
    spanner.lock_owner = "load-123"

    result = _adopt("--apply", "--yes")

    assert result.exit_code == 1
    assert "held by 'load-123'" in result.output
    assert spanner.lock_owner == "load-123"
    assert spanner.ddl == []


def test_stops_if_the_schema_changes_before_it_gets_the_lock(
    spanner: FakeSpanner,
) -> None:
    spanner.on_lock = lambda: setattr(spanner, "foreign_keys", [])

    result = _adopt("--apply", "--yes")

    assert result.exit_code == 1
    assert "schema changed" in result.output
    assert spanner.ddl == []
    assert spanner.lock_owner is None


def test_releases_the_lock_when_a_step_fails(
    spanner: FakeSpanner, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        spanner,
        "execute_ddl",
        lambda _: DdlResult(status=ExecutionStatus.ERROR, error_message="boom"),
    )

    result = _adopt("--apply", "--yes")

    assert result.exit_code == 1
    assert "boom" in result.output
    assert spanner.recorded == []
    assert spanner.lock_owner is None


def test_asks_before_changing_the_database(spanner: FakeSpanner) -> None:
    result = _adopt("--apply", user_input="n\n")

    assert result.exit_code == 0
    assert "Cancelled" in result.output
    assert spanner.ddl == []


@pytest.mark.parametrize(
    ("attribute", "value", "message"),
    [
        ("foreign_keys", [["FKObject", "YES"]], "is enforced"),
        ("endpoint", "//example/publishers/google/models/other", "uses endpoint"),
        ("linked_edge_columns", LINKED_EDGE_COLUMNS[:-1], "don't match"),
        ("linked_edge_key", [["predicate"]], "don't match"),
        ("tables", ["Edge", "IngestionLock"], "no Node table"),
        ("fail_queries_with", "table_constraints", "Couldn't read the schema: denied"),
    ],
)
def test_stops_on_an_unexpected_schema(
    spanner: FakeSpanner, attribute: str, value: object, message: str
) -> None:
    setattr(spanner, attribute, value)

    result = _adopt("--apply", "--yes")

    assert result.exit_code == 1
    assert message in result.output
    assert spanner.ddl == []
    assert spanner.recorded == []
