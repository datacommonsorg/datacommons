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
import pytest
from datacommons_admin.core.terraform.models import TerraformOutputs
from datacommons_admin.core.version_check import (
    SKIP_VERSION_CHECK_ENV,
    UPGRADE_GUIDE_URL,
    check_cli_matches_deployment,
    parse_release_version,
    resolve_deployed_version,
    warn_on_deployment_version_after_migration,
)


def _make_tf(**overrides: str | None) -> TerraformOutputs:
    base = {
        "project_id": "test-proj",
        "region": "us-central1",
        "ingestion_service_url": "https://helper",
        "ingestion_workflow_name": "wf",
        "ingestion_workflow_service_account_email": "sa@test-proj.iam.gserviceaccount.com",
    }
    base.update(overrides)
    return TerraformOutputs(**base)


def test_parse_release_version_ordering() -> None:
    # Test: PEP 440 version parsing and chronological ordering.
    # Situation: Versions spanning dev, alpha, beta, rc, and final releases.
    # Expectation: Sort keys order strictly according to PEP 440 precedence.
    ordered = [
        "1.1.7",
        "1.1.8.dev0",
        "1.1.8a1",
        "1.1.8b1",
        "1.1.8rc1.dev0",
        "1.1.8rc1",
        "1.1.8rc2",
        "1.1.8",
        "v1.2.0",
    ]
    parsed = [parse_release_version(v) for v in ordered]
    assert all(p is not None for p in parsed)
    assert parsed == sorted(parsed)
    assert parse_release_version("latest") is None
    assert parse_release_version("dev-calinc") is None
    assert parse_release_version("1574ed3-79627f8") is None


def test_resolve_deployed_version_prefers_explicit_dcp_version() -> None:
    # Test: Explicit dcp_version output resolution.
    # Situation: dcp_version is set alongside image outputs.
    # Expectation: Explicit dcp_version takes precedence and strips leading 'v'.
    tf = _make_tf(
        dcp_version="v1.1.8",
        datacommons_services_image="gcr.io/datcom-ci/datacommons-services:1.1.7",
    )
    resolved = resolve_deployed_version(tf)
    assert resolved.kind == "release"
    assert resolved.version == "1.1.8"


def test_resolve_deployed_version_fallback_to_artifact_outputs() -> None:
    # Test: Backwards-compatible fallback for v1.1.6 and v1.1.7 Terraform states.
    # Situation: dcp_version is absent, but the 5 artifact outputs share tag 1.1.7.
    # Expectation: Resolves as release version 1.1.7.
    tf = _make_tf(
        datacommons_services_image="gcr.io/datcom-ci/datacommons-services:1.1.7",
        ingestion_helper_image="gcr.io/datcom-ci/datacommons-ingestion-helper:1.1.7",
        ingestion_preprocessing_image="gcr.io/datcom-ci/datacommons-data:1.1.7",
        ingestion_postprocessing_image="gcr.io/datcom-ci/datacommons-aggregation-helper:1.1.7",
        ingestion_dataflow_template_gcs_path="gs://datcom-templates/templates/flex/ingestion-1.1.7.json",
    )
    resolved = resolve_deployed_version(tf)
    assert resolved.kind == "release"
    assert resolved.version == "1.1.7"


def test_resolve_deployed_version_handles_partial_non_null_outputs() -> None:
    # Test: Partial module deployments (e.g., serving disabled).
    # Situation: Only ingestion outputs are populated; services image is None.
    # Expectation: Resolves release version from the non-null outputs.
    tf = _make_tf(
        datacommons_services_image=None,
        ingestion_helper_image="gcr.io/datcom-ci/datacommons-ingestion-helper:1.1.7",
    )
    resolved = resolve_deployed_version(tf)
    assert resolved.kind == "release"
    assert resolved.version == "1.1.7"


def test_resolve_deployed_version_detects_pre_1_1_6() -> None:
    # Test: Pre-1.1.6 state detection.
    # Situation: dcp_version and all 5 artifact outputs are None.
    # Expectation: Classifies deployment as pre_1_1_6.
    resolved = resolve_deployed_version(_make_tf())
    assert resolved.kind == "pre_1_1_6"


def test_resolve_deployed_version_detects_non_release_and_mixed() -> None:
    # Test: Dev tags and mixed release versions.
    # Situation: One stack uses 'latest'/'stable'; another mixes 1.1.7 and 1.1.8.
    # Expectation: Classifies non-release and mixed release accurately.
    dev_tf = _make_tf(
        datacommons_services_image="gcr.io/datcom-ci/datacommons-services:latest",
        ingestion_dataflow_template_gcs_path="gs://datcom-templates/templates/flex/ingestion-stable.json",
    )
    assert resolve_deployed_version(dev_tf).kind == "non_release"

    mixed_tf = _make_tf(
        datacommons_services_image="gcr.io/datcom-ci/datacommons-services:1.1.8",
        ingestion_helper_image="gcr.io/datcom-ci/datacommons-ingestion-helper:1.1.7",
    )
    mixed = resolve_deployed_version(mixed_tf)
    assert mixed.kind == "mixed_release"
    assert mixed.versions == ("1.1.7", "1.1.8")


def test_check_cli_matches_deployment_passes_on_match(
    capsys: pytest.CaptureFixture[str],
) -> None:
    check_cli_matches_deployment(
        _make_tf(dcp_version="1.1.8"),
        command_hint="ingest start ...",
        cli_version="1.1.8",
    )
    assert capsys.readouterr().out == ""


def test_check_cli_matches_deployment_cli_newer_than_infra() -> None:
    # Test: CLI newer than deployed infrastructure.
    # Situation: CLI v1.1.8 runs against a v1.1.7 deployment.
    # Expectation: Fails with both pin-to-1.1.7 command and upgrade guide link.
    with pytest.raises(click.ClickException) as exc_info:
        check_cli_matches_deployment(
            _make_tf(dcp_version="1.1.7"),
            command_hint="ingest start ...",
            cli_version="1.1.8",
        )
    msg = exc_info.value.format_message()
    assert "CLI is v1.1.8, but deployed infrastructure is v1.1.7" in msg
    assert "uvx datacommons-cli==1.1.7 admin ingest start ..." in msg
    assert UPGRADE_GUIDE_URL in msg


def test_check_cli_matches_deployment_cli_older_than_infra() -> None:
    # Test: CLI older than deployed infrastructure.
    # Situation: CLI v1.1.7 runs against a v1.1.8 deployment.
    # Expectation: Fails telling user to run CLI v1.1.8 (without upgrade link).
    with pytest.raises(click.ClickException) as exc_info:
        check_cli_matches_deployment(
            _make_tf(dcp_version="1.1.8"),
            command_hint="ingest start ...",
            cli_version="1.1.7",
        )
    msg = exc_info.value.format_message()
    assert "CLI is v1.1.7, but deployed infrastructure is v1.1.8" in msg
    assert "uvx datacommons-cli==1.1.8 admin ingest start ..." in msg
    assert UPGRADE_GUIDE_URL not in msg


def test_check_cli_matches_deployment_pre_1_1_6_fails_fast() -> None:
    with pytest.raises(click.ClickException) as exc_info:
        check_cli_matches_deployment(
            _make_tf(),
            command_hint="ingest start ...",
            cli_version="1.1.8",
        )
    msg = exc_info.value.format_message()
    assert "v1.1.5 or earlier" in msg
    assert UPGRADE_GUIDE_URL in msg
    assert SKIP_VERSION_CHECK_ENV in msg


def test_check_cli_matches_deployment_non_release_warns_not_fails(
    capsys: pytest.CaptureFixture[str],
) -> None:
    check_cli_matches_deployment(
        _make_tf(dcp_version="latest"),
        command_hint="ingest start ...",
        cli_version="1.1.8",
    )
    out = capsys.readouterr().out
    assert "Warning:" in out
    assert "non-release version 'latest'" in out


def test_check_cli_matches_deployment_env_override_warns_and_skips(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(SKIP_VERSION_CHECK_ENV, "1")
    check_cli_matches_deployment(
        _make_tf(dcp_version="1.1.7"),
        command_hint="ingest start ...",
        cli_version="1.1.8",
    )
    out = capsys.readouterr().out
    assert "Warning:" in out
    assert SKIP_VERSION_CHECK_ENV in out


def test_warn_on_deployment_version_after_migration_direction_aware(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Infra behind CLI (normal upgrade path) -> remind to run terraform apply.
    warn_on_deployment_version_after_migration(
        _make_tf(dcp_version="1.1.7"), cli_version="1.1.8"
    )
    out_behind = capsys.readouterr().out
    assert "still on v1.1.7" in out_behind
    assert "terraform init -upgrade && terraform apply" in out_behind

    # Infra ahead of CLI -> warn to re-run migrate-db with newer CLI.
    warn_on_deployment_version_after_migration(
        _make_tf(dcp_version="1.1.8"), cli_version="1.1.7"
    )
    out_ahead = capsys.readouterr().out
    assert "newer than CLI v1.1.7" in out_ahead
    assert "uvx datacommons-cli==1.1.8 admin migrate-db" in out_ahead

    # Matching or non-release -> silent.
    warn_on_deployment_version_after_migration(
        _make_tf(dcp_version="1.1.8"), cli_version="1.1.8"
    )
    warn_on_deployment_version_after_migration(
        _make_tf(dcp_version="latest"), cli_version="1.1.8"
    )
    assert capsys.readouterr().out == ""
