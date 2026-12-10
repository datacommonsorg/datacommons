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
from datacommons_admin.init.utils.scaffold_utils import _get_github_templates


def test_get_github_templates_rejects_non_https_scheme() -> None:
    with (
        patch(
            "datacommons_admin.init.utils.scaffold_utils.GITHUB_RAW_BASE_URL",
            "file:///etc/passwd",
        ),
        pytest.raises(ValueError, match="Unexpected template URL"),
    ):
        _get_github_templates("main")


def test_get_github_templates_rejects_unexpected_host() -> None:
    with (
        patch(
            "datacommons_admin.init.utils.scaffold_utils.GITHUB_RAW_BASE_URL",
            "https://evil.example.com/datacommonsorg/datacommons",
        ),
        pytest.raises(ValueError, match="Unexpected template URL"),
    ):
        _get_github_templates("main")


@pytest.mark.parametrize(
    "bad_ref",
    [
        "../../other-org/other-repo/main",
        "../other-repo/main",
        "%2e%2e/%2e%2e/other-org/other-repo/main",
        "main?token=leak",
        "main#fragment",
    ],
)
def test_get_github_templates_rejects_traversal_query_and_fragment(
    bad_ref: str,
) -> None:
    with pytest.raises(ValueError, match="Unexpected template URL"):
        _get_github_templates(bad_ref)


@pytest.mark.parametrize("ref", ["v1.1.7", "main", "dwnoble/feature-branch"])
def test_get_github_templates_fetches_all_four_files(ref: str) -> None:
    mock_resp = MagicMock()
    mock_resp.read.return_value = b"content"
    mock_resp.__enter__.return_value = mock_resp

    with patch(
        "datacommons_admin.init.utils.scaffold_utils.urllib.request.urlopen",
        return_value=mock_resp,
    ) as mock_urlopen:
        result = _get_github_templates(ref)

    assert result == ("content", "content", "content", "content")
    assert mock_urlopen.call_count == 4
