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

import pytest
import requests
from datacommons_admin.core.clients.ingestion_helper_client import IngestionHelperClient
from google.auth.transport.requests import AuthorizedSession


@pytest.mark.parametrize(
    "base_url",
    [
        "http://localhost:8081",
        "http://localhost:8081/",
        "https://localhost:8443",
        "HTTP://LOCALHOST:8081",
        "http://127.0.0.1:8081",
        "http://[::1]:8081",
    ],
)
@patch("datacommons_admin.core.clients.ingestion_helper_client.id_token.fetch_id_token")
@patch("datacommons_admin.core.clients.ingestion_helper_client.google.auth.default")
def test_local_urls_bypass_gcp_auth(
    mock_auth_default: MagicMock,
    mock_fetch_id_token: MagicMock,
    base_url: str,
) -> None:
    client = IngestionHelperClient(base_url=base_url)

    assert isinstance(client.session, requests.Session)
    assert not isinstance(client.session, AuthorizedSession)
    mock_auth_default.assert_not_called()
    mock_fetch_id_token.assert_not_called()


@pytest.mark.parametrize(
    "base_url",
    [
        "https://localhost.attacker.com",
        "https://127.0.0.1.attacker.com",
        "https://attacker.com/localhost",
        "https://attacker.com/?host=127.0.0.1",
        "https://localhost@attacker.com",
        "https://127.0.0.1@attacker.com",
        "https://my-localhost.run.app",
        "https://sub.localhost",
        "https://ingestion-helper-abc123-uc.a.run.app",
        "ftp://localhost:8081",
        "localhost:8081",
    ],
)
@patch("datacommons_admin.core.clients.ingestion_helper_client.AuthorizedSession")
@patch(
    "datacommons_admin.core.clients.ingestion_helper_client.id_token.fetch_id_token",
    return_value="mock-id-token",
)
@patch(
    "datacommons_admin.core.clients.ingestion_helper_client.google.auth.default",
    return_value=(MagicMock(), "mock-project"),
)
def test_non_local_urls_require_gcp_auth(
    mock_auth_default: MagicMock,
    mock_fetch_id_token: MagicMock,
    mock_authorized_session: MagicMock,
    base_url: str,
) -> None:
    client = IngestionHelperClient(base_url=base_url)

    mock_auth_default.assert_called_once_with()
    mock_fetch_id_token.assert_called_once_with(client.auth_req, base_url.rstrip("/"))
    mock_authorized_session.assert_called_once()
    assert client.session is mock_authorized_session.return_value
