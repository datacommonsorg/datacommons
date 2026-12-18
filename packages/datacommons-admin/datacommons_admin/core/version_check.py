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

import os
import re
from dataclasses import dataclass
from typing import Literal

import click

from datacommons_admin import __version__
from datacommons_admin.core.terraform.models import TerraformOutputs

SKIP_VERSION_CHECK_ENV = "DC_SKIP_VERSION_CHECK"
UPGRADE_GUIDE_URL = "https://docs.datacommons.org/dcp/update.html"

# Matches PEP 440 / SemVer release versions used by DCP (e.g., 1.1.7, 1.1.8rc1, 1.2.0.dev0).
_RELEASE_VERSION_RE = re.compile(
    r"^(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?(?:\.dev(\d+))?$"
)
_PRE_RANK = {"a": 0, "b": 1, "rc": 2}
_DATAFLOW_TEMPLATE_RE = re.compile(r"/ingestion-([^/]+)\.json$")


@dataclass(frozen=True)
class DeployedVersion:
    """Version classification resolved from Terraform deployment outputs."""

    kind: Literal["release", "non_release", "mixed_release", "pre_1_1_6"]
    version: str | None = None
    versions: tuple[str, ...] = ()


def should_skip_version_check() -> bool:
    """Returns True when DC_SKIP_VERSION_CHECK is enabled in the environment."""
    return os.getenv(SKIP_VERSION_CHECK_ENV, "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _normalize_version(raw: str) -> str:
    return raw.strip().lstrip("v").strip()


def parse_release_version(version: str) -> tuple[int, ...] | None:
    """Parses a DCP release version into a PEP 440 sortable tuple, or None if non-release."""
    normalized = _normalize_version(version)
    match = _RELEASE_VERSION_RE.match(normalized)
    if not match:
        return None
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    pre_kind, pre_num_str, dev_num_str = match.group(4), match.group(5), match.group(6)

    if pre_kind is not None:
        pre_rank = _PRE_RANK[pre_kind]
        pre_num = int(pre_num_str)
    elif dev_num_str is not None:
        # PEP 440: X.Y.Z.devN sorts before X.Y.Za0.
        pre_rank = -1
        pre_num = 0
    else:
        pre_rank = 3
        pre_num = 0

    dev_rank = 0 if dev_num_str is not None else 1
    dev_num = int(dev_num_str) if dev_num_str is not None else 0
    return (major, minor, patch, pre_rank, pre_num, dev_rank, dev_num)


def _extract_image_tag(image_uri: str) -> str:
    """Extracts the tag from a container image URI, or returns the URI if digest-only."""
    without_digest = image_uri.split("@", 1)[0]
    last_slash = without_digest.rfind("/")
    last_colon = without_digest.rfind(":")
    if last_colon > last_slash:
        return _normalize_version(without_digest[last_colon + 1 :])
    return image_uri.strip()


def _extract_template_tag(template_gcs_path: str) -> str:
    """Extracts the version tag from an ingestion Dataflow Flex Template GCS path."""
    without_generation = template_gcs_path.split("#", 1)[0]
    match = _DATAFLOW_TEMPLATE_RE.search(without_generation)
    if match:
        return _normalize_version(match.group(1))
    return template_gcs_path.strip()


def resolve_deployed_version(tf: TerraformOutputs) -> DeployedVersion:
    """Determines the deployed DCP version from Terraform outputs.

    Prefers the explicit `dcp_version` output (added after v1.1.7). For v1.1.6 and
    v1.1.7 states without `dcp_version`, inspects the non-null container image and
    Dataflow template outputs. When all version and artifact outputs are absent,
    classifies the deployment as pre-1.1.6.
    """
    if tf.dcp_version:
        normalized = _normalize_version(tf.dcp_version)
        if parse_release_version(normalized) is not None:
            return DeployedVersion(kind="release", version=normalized)
        return DeployedVersion(kind="non_release", version=normalized)

    image_outputs = (
        tf.datacommons_services_image,
        tf.ingestion_helper_image,
        tf.ingestion_preprocessing_image,
        tf.ingestion_postprocessing_image,
    )
    tags = [_extract_image_tag(uri) for uri in image_outputs if uri]

    if tf.ingestion_dataflow_template_gcs_path:
        tags.append(_extract_template_tag(tf.ingestion_dataflow_template_gcs_path))

    if not tags:
        return DeployedVersion(kind="pre_1_1_6")

    unique_tags = list(dict.fromkeys(tags))
    non_release_tags = [t for t in unique_tags if parse_release_version(t) is None]
    if non_release_tags:
        return DeployedVersion(
            kind="non_release",
            version=non_release_tags[0],
            versions=tuple(unique_tags),
        )

    if len(unique_tags) == 1:
        return DeployedVersion(kind="release", version=unique_tags[0])

    sorted_versions = tuple(
        sorted(unique_tags, key=lambda v: parse_release_version(v) or ())
    )
    return DeployedVersion(kind="mixed_release", versions=sorted_versions)


def check_cli_matches_deployment(
    tf: TerraformOutputs,
    *,
    command_hint: str,
    cli_version: str = __version__,
) -> None:
    """Verifies the CLI release version matches the deployed Terraform version.

    Raises:
        click.ClickException: If the CLI and deployed release versions do not match.
    """
    if should_skip_version_check():
        click.secho(
            f"Warning: {SKIP_VERSION_CHECK_ENV} is set; skipping CLI and deployment version checks.",
            fg="yellow",
        )
        return

    cli_norm = _normalize_version(cli_version)
    cli_parsed = parse_release_version(cli_norm)
    if cli_parsed is None:
        click.secho(
            f"Warning: CLI uses non-release version '{cli_norm}'; skipping version check.",
            fg="yellow",
        )
        return

    deployed = resolve_deployed_version(tf)

    if deployed.kind == "non_release":
        click.secho(
            f"Warning: Deployed infrastructure uses non-release version '{deployed.version}'; "
            f"skipping strict version check against CLI v{cli_norm}.",
            fg="yellow",
        )
        return

    if deployed.kind == "pre_1_1_6":
        raise click.ClickException(
            f"Version mismatch: CLI is v{cli_norm}, but deployed infrastructure appears to be "
            "v1.1.5 or earlier.\n"
            f"To upgrade your deployment to v{cli_norm}, follow: {UPGRADE_GUIDE_URL}\n"
            f"To bypass this check in an emergency, set {SKIP_VERSION_CHECK_ENV}=1."
        )

    if deployed.kind == "mixed_release":
        versions_str = ", ".join(f"v{v}" for v in deployed.versions)
        raise click.ClickException(
            f"Version mismatch: deployed infrastructure has mixed release versions ({versions_str}), "
            f"while CLI is v{cli_norm}.\n"
            f"Finish aligning your deployment by following: {UPGRADE_GUIDE_URL}\n"
            f"To bypass this check in an emergency, set {SKIP_VERSION_CHECK_ENV}=1."
        )

    if deployed.version is None or deployed.version == cli_norm:
        return

    deployed_parsed = parse_release_version(deployed.version)
    if deployed_parsed is None:
        return

    if cli_parsed > deployed_parsed:
        raise click.ClickException(
            f"Version mismatch: CLI is v{cli_norm}, but deployed infrastructure is v{deployed.version}.\n"
            f"To keep using v{deployed.version}, run: uvx datacommons-cli=={deployed.version} admin {command_hint}\n"
            f"To upgrade your deployment to v{cli_norm}, follow: {UPGRADE_GUIDE_URL}"
        )

    raise click.ClickException(
        f"Version mismatch: CLI is v{cli_norm}, but deployed infrastructure is v{deployed.version}.\n"
        f"Run with the matching CLI version: uvx datacommons-cli=={deployed.version} admin {command_hint}"
    )


def warn_on_deployment_version_after_migration(
    tf: TerraformOutputs | None,
    *,
    cli_version: str = __version__,
) -> None:
    """Prints a direction-aware reminder after `migrate-db` if infra differs from CLI."""
    if tf is None:
        return

    cli_norm = _normalize_version(cli_version)
    cli_parsed = parse_release_version(cli_norm)
    if cli_parsed is None:
        return

    deployed = resolve_deployed_version(tf)

    if deployed.kind == "non_release":
        return

    if deployed.kind == "pre_1_1_6":
        click.secho(
            f"\nNote: Deployed infrastructure appears to be v1.1.5 or earlier (CLI is v{cli_norm}). "
            f"Finish upgrading with 'terraform init -upgrade && terraform apply' (see {UPGRADE_GUIDE_URL}).",
            fg="yellow",
        )
        return

    if deployed.kind == "mixed_release":
        versions_str = ", ".join(f"v{v}" for v in deployed.versions)
        click.secho(
            f"\nNote: Deployed infrastructure has mixed versions ({versions_str}). "
            "Run 'terraform init -upgrade && terraform apply' to finish aligning your deployment.",
            fg="yellow",
        )
        return

    if deployed.version is None or deployed.version == cli_norm:
        return

    deployed_parsed = parse_release_version(deployed.version)
    if deployed_parsed is None:
        return

    if deployed_parsed < cli_parsed:
        click.secho(
            f"\nNote: Deployed infrastructure is still on v{deployed.version} (CLI is v{cli_norm}). "
            "Run 'terraform init -upgrade && terraform apply' to finish upgrading.",
            fg="yellow",
        )
        return

    click.secho(
        f"\nWarning: Deployed infrastructure is on v{deployed.version}, which is newer than CLI v{cli_norm}. "
        f"Re-run migrations with: uvx datacommons-cli=={deployed.version} admin migrate-db",
        fg="yellow",
    )
