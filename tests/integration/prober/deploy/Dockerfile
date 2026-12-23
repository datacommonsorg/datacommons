# Copyright 2026 Google LLC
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

FROM python:3.13-alpine

# Copy standalone binaries for terraform, uv, and Google Cloud CLI (alpine build)
COPY --from=hashicorp/terraform:1.17 /bin/terraform /usr/local/bin/terraform
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/
COPY --from=gcr.io/google.com/cloudsdktool/google-cloud-cli:alpine /google-cloud-sdk /google-cloud-sdk

# Cache-buster passed by Cloud Build so --cache-from never serves stale OS security patches
ARG OS_PATCH_DATE=unknown

# Patch base OS packages and install minimal runtime dependencies (ca-certificates, git).
# Intentionally unpinned so rebuilds always pick up latest Alpine security patches.
# hadolint ignore=DL3018
RUN apk upgrade --no-cache \
    && apk add --no-cache \
    ca-certificates \
    git

WORKDIR /app

# Environment settings to eliminate build caches and runtime buffering.
# CRC32C_PURE_PYTHON=1 avoids requiring a C compiler for google-crc32c on musllinux
# (both during build-time uv sync and runtime `uv tool run --from git+...`).
ARG COMMIT_SHA=unknown
ENV COMMIT_SHA=$COMMIT_SHA \
    PATH="/google-cloud-sdk/bin:$PATH" \
    CLOUDSDK_PYTHON=/usr/local/bin/python3 \
    CRC32C_PURE_PYTHON=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_NO_CACHE=1

# 1. Copy dependency specifications, project metadata, and workspace packages
COPY pyproject.toml uv.lock VERSION README.md LICENSE ./
COPY packages/ ./packages/

# 2. Pre-install only runtime + test dependencies (excludes lint/dev tools such as pre-commit/virtualenv)
RUN uv sync --frozen --no-default-groups --group test

# Prevent runtime `uv run` calls from re-syncing omitted dev/lint dependency groups
ENV UV_NO_SYNC=1

# 3. Copy test harness and runner
COPY tests/ ./tests/

# 4. Create dedicated non-root user with a writable home directory (for gcloud/terraform/uv)
RUN addgroup -S -g 1001 datacommons-runner \
    && adduser -S -h /home/datacommons-runner -u 1001 -G datacommons-runner datacommons-runner \
    && mkdir -p /home/datacommons-runner \
    && chown -R datacommons-runner:datacommons-runner /app /home/datacommons-runner

USER 1001:1001
ENV HOME=/home/datacommons-runner

# 5. Smoke-test runtime binaries, writable HOME, and Python imports as the non-root user
RUN test -w "$HOME" \
    && gcloud --version \
    && gcloud config list \
    && terraform version \
    && git --version \
    && uv --version \
    && uv run python -c "import google_crc32c, google.cloud.storage, google.cloud.spanner, cryptography, certifi" \
    && uv run python tests/integration/prober/prober_runner.py --help > /dev/null

# Default entrypoint executes the ephemeral prober runner (Provision -> Test -> Destroy)
ENTRYPOINT ["uv", "run", "python", "tests/integration/prober/prober_runner.py"]
