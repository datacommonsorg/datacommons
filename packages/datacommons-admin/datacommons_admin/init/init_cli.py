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

import click

from datacommons_admin import __version__
from datacommons_admin.core.terraform.state import get_default_state_prefix
from datacommons_admin.init.utils.gcs_utils import (
    DEFAULT_BUCKET_LOCATION,
    _configure_remote_state,
)
from datacommons_admin.init.utils.scaffold_utils import (
    _check_existing_files,
    _resolve_project_config,
    _setup_dcp_config_dir,
)
from datacommons_admin.init.utils.secret_utils import (
    _configure_dc_api_key_secret,
)


@click.command()
@click.option(
    "--project-id",
    default="",
    help="Google Cloud Platform project ID used for all resources related to your Data Commons instance.",
)
@click.option(
    "--instance-name",
    "--namespace",
    default="",
    help="Instance name that serves as prefix for provisioned resources. (Deprecated alias: --namespace)",
)
@click.option(
    "--dc-api-key-secret-id",
    default="",
    help="Name of an existing Secret Manager secret in --project-id that holds the Data Commons API key. Defaults to creating or reusing <instance-name>-dc-api-key.",
)
@click.option(
    "--dc-api-key",
    default="",
    envvar="DC_API_KEY",
    help="Deprecated as a CLI flag: Data Commons API key. Prefer setting the DC_API_KEY environment variable, using the interactive hidden prompt, or passing --dc-api-key-secret-id.",
)
@click.option(
    "--tf-git-ref",
    default=f"v{__version__}",
    show_default=True,
    help="Git ref for module source.",
)
@click.option(
    "--force", is_flag=True, help="Overwrite existing generated files if present."
)
@click.option(
    "--tf-remote-state/--no-tf-remote-state",
    default=True,
    help="Enable or disable Terraform remote state management in Google Cloud Storage. Disabling ignores other --tf-state-* flags.",
)
@click.option(
    "--tf-state-bucket",
    default="",
    help="Google Cloud Storage bucket for Terraform remote state. Generates a default name if omitted. Prompts to create the bucket if it is missing.",
)
@click.option(
    "--tf-state-bucket-location",
    default=DEFAULT_BUCKET_LOCATION,
    show_default=True,
    help="Google Cloud Storage bucket location if a new bucket needs to be created.",
)
@click.option(
    "--tf-state-prefix",
    default="",
    help="Google Cloud Storage object prefix for Terraform state file (default: terraform/state/{instance_name}).",
)
@click.pass_context
def init(
    ctx: click.Context,
    project_id: str,
    instance_name: str,
    dc_api_key_secret_id: str,
    dc_api_key: str,
    tf_git_ref: str,
    *,
    force: bool,
    tf_remote_state: bool,
    tf_state_bucket: str,
    tf_state_bucket_location: str,
    tf_state_prefix: str,
) -> None:
    """Initialize Terraform scaffolding for Data Commons administration/infrastructure."""
    click.secho("Data Commons Admin Init", fg="cyan", bold=True)

    if ctx.get_parameter_source("dc_api_key") == click.core.ParameterSource.COMMANDLINE:
        click.secho(
            "  [!] Warning: Passing --dc-api-key on the command line is deprecated as it exposes your key in shell history and process listings. "
            "Set the DC_API_KEY environment variable, use the interactive prompt, or pass --dc-api-key-secret-id instead.",
            fg="yellow",
        )

    # 1. Project Configs
    click.secho("\n[Project configuration]", fg="cyan", bold=True)
    click.secho("Configuring project settings...", fg="bright_black")
    resolved_project_id, resolved_instance_name, target_dir = _resolve_project_config(
        project_id, instance_name, force=force
    )

    # Refuse to overwrite existing files unless --force is specified
    _check_existing_files(target_dir, use_remote_state=tf_remote_state, force=force)

    # 2. Secret Manager setup. Runs before anything else is created so a
    # disabled API or missing permission stops init cleanly, not half way.
    click.secho("\n[Data Commons API key]", fg="cyan", bold=True)
    dc_api_key_secret_name = _configure_dc_api_key_secret(
        resolved_project_id,
        resolved_instance_name,
        dc_api_key_secret_id,
        dc_api_key,
    )

    # 3. Terraform Setup
    click.secho("\n[Terraform backend setup]", fg="cyan", bold=True)
    click.secho("Configuring backend for Terraform state...", fg="bright_black")
    if not tf_remote_state:
        click.echo("  Using local backend for Terraform state.")

    resolved_bucket_name = (
        _configure_remote_state(
            resolved_project_id,
            resolved_instance_name,
            tf_state_bucket,
            tf_state_bucket_location,
        )
        if tf_remote_state
        else ""
    )

    resolved_tf_state_prefix = tf_state_prefix.strip() or get_default_state_prefix(
        resolved_instance_name
    )

    # 4. DCP config dir setup
    click.secho("\n[DCP configuration]", fg="cyan", bold=True)
    click.secho("Setting up configuration files...", fg="bright_black")
    _setup_dcp_config_dir(
        target_dir,
        resolved_project_id,
        resolved_instance_name,
        resolved_bucket_name,
        resolved_tf_state_prefix,
        dc_api_key_secret_name,
        tf_git_ref,
        use_remote_state=tf_remote_state,
    )

    click.secho(
        f"Customize variables in {resolved_instance_name}/terraform.tfvars as needed.",
        fg="green",
    )
    click.secho(
        "Refer to documentation for more info and next steps.",
        fg="green",
    )
