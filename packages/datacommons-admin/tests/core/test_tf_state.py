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

from unittest.mock import MagicMock, patch

import click
import pytest
from datacommons_admin.core.terraform.state import (
    _parse_gcs_uri,
    _parse_terraform_state_outputs,
    _resolve_remote_state_gcs_uri,
    get_terraform_outputs,
)
from google.cloud.exceptions import NotFound


@patch("google.cloud.storage.Client")
def test_get_terraform_outputs_from_gcs_canonical_success(
    mock_storage_client: MagicMock, mock_tf_output_spanner: str
) -> None:
    mock_client_inst = MagicMock()
    mock_storage_client.return_value = mock_client_inst
    mock_bucket = MagicMock()
    mock_client_inst.bucket.return_value = mock_bucket
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob

    state_content = f'{{"version": 4, "outputs": {mock_tf_output_spanner}}}'
    mock_blob.download_as_text.return_value = state_content

    tf = get_terraform_outputs(
        project_id="mock-project",
        instance_name="mock-instance",
    )
    assert tf.project_id == "mock-proj"
    mock_storage_client.assert_called_with(project="mock-project")
    mock_client_inst.bucket.assert_called_once_with(
        "tf-state-mock-instance-mock-project"
    )
    mock_bucket.blob.assert_called_once_with(
        "terraform/state/mock-instance/default.tfstate"
    )
    mock_blob.download_as_text.assert_called_once()


@patch("google.cloud.storage.Client")
def test_get_terraform_outputs_from_gcs_location_success(
    mock_storage_client: MagicMock, mock_tf_output_spanner: str
) -> None:
    mock_client_inst = MagicMock()
    mock_storage_client.return_value = mock_client_inst
    mock_bucket = MagicMock()
    mock_client_inst.bucket.return_value = mock_bucket
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob

    state_content = f'{{"version": 4, "outputs": {mock_tf_output_spanner}}}'
    mock_blob.download_as_text.return_value = state_content

    tf = get_terraform_outputs(
        tf_state_location="gs://custom-bucket/custom-prefix/state.tfstate"
    )
    assert tf.project_id == "mock-proj"
    mock_storage_client.assert_called_once_with()
    mock_client_inst.bucket.assert_called_once_with("custom-bucket")
    mock_bucket.blob.assert_called_once_with("custom-prefix/state.tfstate")
    mock_blob.download_as_text.assert_called_once()


def test_get_terraform_outputs_from_gcs_invalid_uri() -> None:
    with pytest.raises(click.ClickException, match="Invalid GCS URI"):
        get_terraform_outputs(tf_state_location="https://not-gcs.com/state.tfstate")


@patch("google.cloud.storage.Client")
def test_get_terraform_outputs_from_gcs_not_found(
    mock_storage_client: MagicMock,
) -> None:
    mock_client_inst = MagicMock()
    mock_storage_client.return_value = mock_client_inst
    mock_bucket = MagicMock()
    mock_client_inst.bucket.return_value = mock_bucket
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob
    mock_blob.download_as_text.side_effect = NotFound("404 File Not Found")

    with pytest.raises(click.ClickException, match="Terraform state file not found"):
        get_terraform_outputs(
            project_id="mock-project",
            instance_name="mock-instance",
        )


@patch("google.cloud.storage.Client")
def test_get_terraform_outputs_from_gcs_invalid_json(
    mock_storage_client: MagicMock,
) -> None:
    mock_client_inst = MagicMock()
    mock_storage_client.return_value = mock_client_inst
    mock_bucket = MagicMock()
    mock_client_inst.bucket.return_value = mock_bucket
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob
    mock_blob.download_as_text.return_value = "invalid-json-content"

    with pytest.raises(click.ClickException, match="Failed to parse Terraform state"):
        get_terraform_outputs(
            project_id="mock-project",
            instance_name="mock-instance",
        )


@patch("google.cloud.storage.Client")
def test_get_terraform_outputs_from_gcs_missing_key(
    mock_storage_client: MagicMock,
) -> None:
    mock_client_inst = MagicMock()
    mock_storage_client.return_value = mock_client_inst
    mock_bucket = MagicMock()
    mock_client_inst.bucket.return_value = mock_bucket
    mock_blob = MagicMock()
    mock_bucket.blob.return_value = mock_blob
    mock_blob.download_as_text.return_value = (
        '{"outputs": {"other_key": {"value": "abc"}}}'
    )

    with pytest.raises(
        click.ClickException,
        match="Required Terraform output 'project_id' is missing or empty",
    ):
        get_terraform_outputs(
            project_id="mock-project",
            instance_name="mock-instance",
        )


def test_get_terraform_outputs_missing_project_or_instance_flag() -> None:
    with pytest.raises(
        click.ClickException,
        match="Both --project-id and --instance-name must be specified together",
    ):
        get_terraform_outputs(project_id="mock-project")

    with pytest.raises(
        click.ClickException,
        match="Both --project-id and --instance-name must be specified together",
    ):
        get_terraform_outputs(instance_name="mock-instance")


def test_parse_gcs_uri_success() -> None:
    bucket, blob = _parse_gcs_uri("gs://my-bucket/path/to/default.tfstate")
    assert bucket == "my-bucket"
    assert blob == "path/to/default.tfstate"


def test_parse_gcs_uri_invalid_scheme() -> None:
    with pytest.raises(click.ClickException, match="Must start with 'gs://'"):
        _parse_gcs_uri("https://storage.googleapis.com/b/o")


def test_parse_gcs_uri_missing_bucket_or_blob() -> None:
    with pytest.raises(
        click.ClickException, match="Must specify bucket and object path"
    ):
        _parse_gcs_uri("gs://bucket-only")

    with pytest.raises(
        click.ClickException, match="Must specify bucket and object path"
    ):
        _parse_gcs_uri("gs:///blob-only")


def test_parse_terraform_state_outputs_success() -> None:
    raw_json = '{"outputs": {"k1": {"value": "v1"}, "bool_k": {"value": false}, "int_k": {"value": 0}}}'
    outputs = _parse_terraform_state_outputs(raw_json, "test-source")
    assert outputs["k1"]["value"] == "v1"
    assert outputs["bool_k"]["value"] is False
    assert outputs["int_k"]["value"] == 0


def test_parse_terraform_state_outputs_errors() -> None:
    with pytest.raises(
        click.ClickException, match="Failed to parse Terraform state.*as valid JSON"
    ):
        _parse_terraform_state_outputs("invalid-json", "test-source")

    with pytest.raises(click.ClickException, match="Expected a JSON object"):
        _parse_terraform_state_outputs('["not", "a", "dict"]', "test-source")

    with pytest.raises(click.ClickException, match="No outputs found"):
        _parse_terraform_state_outputs('{"outputs": {}}', "test-source")


def test_resolve_remote_state_gcs_uri() -> None:
    # Local mode
    assert _resolve_remote_state_gcs_uri() is None

    # Explicit URI mode
    assert (
        _resolve_remote_state_gcs_uri(
            tf_state_location="gs://custom-b/custom-p/custom.tfstate"
        )
        == "gs://custom-b/custom-p/custom.tfstate"
    )

    # Explicit locations are exact object URIs, regardless of file extension.
    assert (
        _resolve_remote_state_gcs_uri(tf_state_location="gs://custom-b/custom-state")
        == "gs://custom-b/custom-state"
    )

    # Canonical project-id + instance-name mode
    assert (
        _resolve_remote_state_gcs_uri(project_id="my-proj", instance_name="my-inst")
        == "gs://tf-state-my-inst-my-proj/terraform/state/my-inst/default.tfstate"
    )


@patch("google.cloud.storage.Client")
def test_get_terraform_outputs_reads_state_params(
    mock_storage_client: MagicMock, mock_tf_output_spanner: str
) -> None:
    mock_blob = mock_storage_client.return_value.bucket.return_value.blob.return_value
    mock_blob.download_as_text.return_value = (
        f'{{"version": 4, "outputs": {mock_tf_output_spanner}}}'
    )

    tf = get_terraform_outputs(
        state_params={
            "project_id": "mock-project",
            "instance_name": "mock-instance",
            "tf_state_location": None,
        }
    )

    assert tf.project_id == "mock-proj"
    mock_storage_client.return_value.bucket.assert_called_once_with(
        "tf-state-mock-instance-mock-project"
    )


def test_get_terraform_outputs_rejects_state_params_with_separate_arguments() -> None:
    with pytest.raises(ValueError, match="not both"):
        get_terraform_outputs(project_id="p", state_params={"project_id": "p"})
