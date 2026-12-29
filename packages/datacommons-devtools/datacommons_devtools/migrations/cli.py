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

"""datacommons_devtools.migrations.cli - Developer DevOps CLI for Schema Migrations.

PURPOSE:
  Provides internal developer CLI tooling for creating and managing
  Spanner schema migrations in packages/datacommons-db.

COMMANDS:
  1. create <NAME> [-d/--description <desc>]
     Auto-generates a timestamped migration script (e.g. 20260819135412_my_change.py)
     pre-populated with license header, SchemaMigration subclass, and UTC ISO-8601 creation_timestamp.

  2. bump <NAME|FILE|PREFIX> [-y/--yes]
     Re-timestamps an existing migration script with the current UTC time (both in filename
     and creation_timestamp attribute). Used when resolving merge conflicts as multiple developers
     add migrations concurrently.

  3. update-golden
     Recompiles the cumulative Spanner DDL schema from all migrations and updates
     packages/datacommons-db/tests/goldens/schema_golden.sql to prevent test drift.

  4. adopt --project-id <ID> --instance-id <ID> --database-id <ID> [--apply] [-y/--yes]
     Starts migration tracking on a database whose schema was changed by hand. Shows the
     plan by default, and only changes the database with --apply.

USAGE EXAMPLES:
  # Create a new migration script
  uv run datacommons-devtools migrations create add_node_tables -d "Add Node and Edge tables"

  # Bump an existing migration script during merge conflict / rebase
  uv run datacommons-devtools migrations bump add_node_tables
  # or by filename
  uv run datacommons-devtools migrations bump 20260819135412_add_node_tables.py

  # Update the golden schema after adding or modifying migrations
  uv run datacommons-devtools migrations update-golden

  # See what it would take to start tracking migrations on an existing database
  uv run datacommons-devtools migrations adopt --project-id my-project --instance-id my-instance --database-id my-db
"""

import datetime

import click
from datacommons_db.clients import SpannerClient
from datacommons_db.migrations import MigrationRunner

from datacommons_devtools.migrations import adopt, utils


@click.group(
    help="DevOps tooling for creating and managing Data Commons migration scripts."
)
def cli() -> None:
    """Data Commons migration devOps CLI."""


@cli.command(name="create")
@click.argument("name", metavar="<NAME>")
@click.option(
    "-d",
    "--description",
    default=None,
    help="Human-readable description of the migration.",
)
def create_command(
    name: str,
    description: str | None = None,
) -> None:
    """Create a new timestamped schema migration script."""
    try:
        # Generate new migration script boilerplate on disk
        target_file, iso_ts, desc = utils.create_migration_file(
            name=name,
            description=description,
        )
    except (ValueError, OSError) as e:
        raise click.ClickException(str(e)) from e

    click.secho("✔ Successfully created migration script:", fg="green", bold=True)
    click.echo(f"  - File:        {target_file.name}")
    click.echo(f"  - Timestamp:   {iso_ts}")
    click.echo(f"  - Description: {desc}")


@cli.command(
    name="bump",
    short_help="Re-timestamp an existing migration script with the current UTC time.",
)
@click.argument("target", metavar="<NAME|FILE|PREFIX>", required=False)
@click.option(
    "-y",
    "--yes",
    is_flag=True,
    default=False,
    help="Automatically confirm bump without interactive prompt.",
)
def bump_command(target: str | None = None, *, yes: bool = False) -> None:
    """Re-timestamp an existing migration script with the current UTC time.

    TARGET (<NAME|FILE|PREFIX>) can be:
      - A migration change name (e.g. 'add_edge_indexes')
      - A 14-digit timestamp prefix (e.g. '20260819135412')
      - A migration filename (e.g. '20260819135412_add_edge_indexes.py')
      - A relative or absolute file path to the migration script
    """
    if not target:
        raise click.UsageError(
            "Missing argument '<NAME|FILE|PREFIX>'.\n\n"
            "Please specify which migration script to bump. Examples:\n"
            "  - By name:     uv run datacommons-devtools migrations bump add_edge_indexes\n"
            "  - By prefix:   uv run datacommons-devtools migrations bump 20260819135412\n"
            "  - By filename: uv run datacommons-devtools migrations bump 20260819135412_add_edge_indexes.py"
        )

    try:
        # Locate target migration file and validate filename format
        file_path = utils.find_migration_file(target)
        match = utils.FILENAME_PATTERN.match(file_path.name)
        if not match:
            raise click.ClickException(
                f"Invalid migration filename format: {file_path.name}"
            )

        # Generate new timestamp and projected filename
        now = datetime.datetime.now(datetime.UTC)
        new_prefix, new_iso = utils.generate_utc_timestamps(now)
        new_filename = f"{new_prefix}_{match.group(2)}.py"

        # Preview planned changes and prompt user for confirmation
        click.echo(f"Found migration script: {file_path.name}")
        click.echo("Planned changes:")
        click.echo(f"  - Rename to:      {new_filename}")
        click.echo(f"  - New timestamp:  {new_iso}")
        if not yes and not click.confirm("Proceed with bump?", default=False):
            click.echo("Aborted without making changes.")
            return

        # Apply timestamp update and rename file
        old_file, new_file, new_iso = utils.update_migration_file(
            target=file_path,
            target_dt=now,
        )
    except (ValueError, OSError) as e:
        raise click.ClickException(str(e)) from e

    click.secho("✔ Successfully bumped migration script:", fg="green", bold=True)
    click.echo(f"  - Old File:      {old_file.name}")
    click.echo(f"  - New File:      {new_file.name}")
    click.echo(f"  - New Timestamp: {new_iso}")


@cli.command(
    name="update-snapshot",
    short_help="Recompile and update the cumulative schema snapshot SQL file.",
)
def update_snapshot_command() -> None:
    """Recompile packages/datacommons-db/tests/snapshots/schema_snapshot.sql from all migration scripts."""

    def _on_progress(msg: str) -> None:
        leading_char = msg.lstrip()[:1]
        match leading_char:
            case "✔":
                click.secho(msg, fg="green")
            case "🔍" | "📦" | "📜" | "⚡" | "🔬" | "🧹":
                click.secho(msg, fg="cyan", bold=True)
            case "🚀":
                click.secho(msg, fg="yellow", bold=True)
            case "ℹ":
                click.secho(msg, fg="bright_black")
            case _:
                click.echo(msg)

    try:
        snapshot_file = utils.update_snapshot_schema(
            progress_callback=_on_progress,
        )
    except (OSError, RuntimeError, ValueError, ConnectionError) as e:
        raise click.ClickException(f"Failed to update schema snapshot: {e}") from e

    click.secho(
        "\n✔ Successfully updated schema snapshot (engine-collapsed):",
        fg="green",
        bold=True,
    )
    click.echo(f"  {snapshot_file}")


def _print_plan(plan: adopt.AdoptionPlan) -> None:
    """Lists what adopting the database would do."""
    if plan.create_tracking_table:
        click.echo("Create the SchemaMigrations table")
    if plan.to_record:
        click.echo("Record as applied, because the database already has them:")
        for m in plan.to_record:
            click.echo(f"  - {m.creation_timestamp}: {m.description}")
    if plan.to_run:
        click.echo("Run, because the database doesn't have them:")
        for m in plan.to_run:
            click.echo(f"  - {m.creation_timestamp}: {m.description}")


@cli.command(
    name="adopt",
    short_help="Start migration tracking on a database that was changed by hand.",
)
@click.option("--project-id", required=True, help="Project of the Spanner instance.")
@click.option("--instance-id", required=True, help="Spanner instance.")
@click.option("--database-id", required=True, help="Spanner database.")
@click.option(
    "--region",
    default="us-central1",
    show_default=True,
    help="Vertex AI region for the embedding model. Only used if the model is missing.",
)
@click.option(
    "--apply",
    "apply_changes",
    is_flag=True,
    help="Change the database. Without this, the command only shows the plan.",
)
@click.option(
    "-y", "--yes", is_flag=True, help="Don't ask for confirmation. Needs --apply."
)
def adopt_command(
    project_id: str,
    instance_id: str,
    database_id: str,
    region: str,
    *,
    apply_changes: bool,
    yes: bool,
) -> None:
    """Start migration tracking on a database whose schema was changed by hand.

    Compares the live schema with our migrations. The ones that are already there are
    recorded in SchemaMigrations, and the rest are run. Back up the database first.
    """
    db_name = f"{project_id}/{instance_id}/{database_id}"
    try:
        runner = MigrationRunner(
            SpannerClient(project_id, instance_id, database_id, region=region)
        )
        plan = adopt.build_plan(runner)
        if plan.is_empty:
            click.secho(
                f"{db_name} is already tracked and up to date.", fg="green", bold=True
            )
            return

        click.secho(f"Plan for {db_name}:", fg="cyan", bold=True)
        _print_plan(plan)
        if not apply_changes:
            click.echo("\nNothing was changed. Add --apply to do this.")
            return
        if not yes and not click.confirm(
            f"\nChange {db_name}? Make sure it has a backup.", default=False
        ):
            click.echo("Cancelled. Nothing was changed.")
            return

        adopt.apply_plan(
            runner, plan, on_progress=lambda msg: click.secho(f"✔ {msg}", fg="green")
        )
    except (RuntimeError, ValueError) as e:
        raise click.ClickException(str(e)) from e

    click.secho(f"{db_name} now tracks its migrations.", fg="green", bold=True)


if __name__ == "__main__":
    cli()
