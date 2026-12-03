# The dev stack's Python image. Every dependency is installed here, so `docker compose up`
# starts a server instead of building one, inference runtime included. Dev only: the source arrives by bind mount and
# uvicorn runs with --reload.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

# The venv lives outside /workspace, which the bind mount shadows at run time.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH

WORKDIR /workspace

COPY pyproject.toml uv.lock ./
COPY docker/install-runtime.sh .github/actions/sync-without-runtime/runtime_closure.py /tmp/

# One extra from uv.lock to add, e.g. `mlflow` (docker/compose.mlflow.yaml); none by default.
ARG VISIONSET_EXTRA=""

# The inference runtime is part of the distribution, so it is in this image. `cpu` takes
# torch from the PyTorch CPU index (a few hundred MB, and what a laptop or macOS/Windows
# Docker VM can use); `lock` takes PyPI's wheels as the lock records them, which bundle CUDA
# on Linux, about three gigabytes more. Every version comes from uv.lock either way. For a
# GPU, docker/compose.gpu.yaml builds a different image.
ARG RUNTIME_PROFILE=cpu

# `--frozen` so the build cannot disagree with CI; `--no-install-project` because the
# project is installed below, in a layer a source edit may invalidate.
RUN --mount=type=cache,target=/root/.cache/uv \
    sh /tmp/install-runtime.sh "${RUNTIME_PROFILE}"

# The bind-mounted source is what runs.
ENV PYTHONPATH=/workspace/src

# Metadata, not code: without a `.dist-info` the entry points are invisible (an empty
# `GET /formats`) and the version falls back to 0.0.0. `-e` so the record points at
# /workspace/src, which is where the mount puts the checkout.
COPY VERSION README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --no-deps -e .

# Run as the developer, not root, or the bind mounts fill with root-owned files. Last,
# because nothing in this image is written at run time. `-o` allows a duplicate id, since
# a host uid may collide with one the base ships. /opt/venv stays root-owned on purpose.
# The Hugging Face cache directory exists here, owned by that uid, because an empty named
# volume mounted on it takes the image's ownership; one Docker created would be root's.
# It stays empty in the image: weights are fetched at run time, never baked in.
ARG VISIONSET_UID=1000
ARG VISIONSET_GID=1000
RUN groupadd -o -g "${VISIONSET_GID}" visionset \
    && useradd -o -u "${VISIONSET_UID}" -g "${VISIONSET_GID}" \
         -m -d /home/visionset -s /bin/sh visionset \
    && mkdir -p /home/visionset/.cache/huggingface \
    && chown -R "${VISIONSET_UID}:${VISIONSET_GID}" /workspace /home/visionset/.cache

ENV HOME=/home/visionset

USER visionset

CMD ["sh", "/workspace/docker/api-dev.sh"]
