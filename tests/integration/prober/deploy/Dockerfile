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

FROM python:3.13-slim

# Copy standalone static binaries for terraform and uv
COPY --from=hashicorp/terraform:1.17 /bin/terraform /bin/terraform
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Cache-buster passed by Cloud Build so --cache-from never serves stale OS security patches
ARG OS_PATCH_DATE=unknown

# Patch base OS packages, install runtime dependencies (ca-certificates, git, google-cloud-cli),
# and remove build-only tools (curl, gnupg) in a single layer.
# Intentionally unpinned so rebuilds always pick up latest Debian/Cloud SDK security patches.
# hadolint ignore=DL3008
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    git \
    gnupg \
    && echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" | tee -a /etc/apt/sources.list.d/google-cloud-sdk.list \
    && curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg | gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg \
    && apt-get update && apt-get install -y --no-install-recommends google-cloud-cli \
    && apt-get purge -y --auto-remove curl gnupg \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man

WORKDIR /app

# Environment settings to eliminate build caches and runtime buffering
ARG COMMIT_SHA=unknown
ENV COMMIT_SHA=$COMMIT_SHA \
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

# 4. Run as a dedicated non-root user with a writable home directory (for gcloud/terraform/uv)
RUN groupadd -r -g 1001 datacommons-runner \
    && useradd -r -m -g 1001 -u 1001 datacommons-runner \
    && chown -R datacommons-runner:datacommons-runner /app

USER 1001:1001
ENV HOME=/home/datacommons-runner

# Default entrypoint executes the ephemeral prober runner (Provision -> Test -> Destroy)
ENTRYPOINT ["uv", "run", "python", "tests/integration/prober/prober_runner.py"]
