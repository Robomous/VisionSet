# The dev stack's api image, explicitly CPU; used only by docker/compose.cpu-inference.yaml.
# Dev only.
#
# Since the runtime became part of the distribution, docker/api.Dockerfile is CPU by default
# and builds the same image; this file survives so the overlay keeps its name and the
# profile stays explicit when the default's build argument is changed. A divergence from
# that file is a bug here, not a variant.
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim

# Same venv path as docker/api.Dockerfile, so the two images are interchangeable.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH

WORKDIR /workspace

COPY pyproject.toml uv.lock ./
COPY docker/install-runtime.sh .github/actions/sync-without-runtime/runtime_closure.py /tmp/

# One extra from uv.lock to add, e.g. `mlflow` (docker/compose.mlflow.yaml); none by default.
ARG VISIONSET_EXTRA=""

# Two interpreters live here and only /opt/venv/bin/python ever serves a request (uvicorn's
# shebang). `uv pip install --system` and a bare `pip` both land in /usr/local, loudly
# successful and invisible to the server, which is why install-runtime.sh targets the venv.
RUN --mount=type=cache,target=/root/.cache/uv \
    sh /tmp/install-runtime.sh cpu

# Resolved off PATH, the way the server's boot resolves uvicorn.
RUN python -c "import sys, torch; \
print('api-cpu-inference:', sys.executable, 'torch', torch.__version__); \
assert sys.executable == '/opt/venv/bin/python', sys.executable; \
assert torch.__version__.endswith('+cpu'), torch.__version__"

# Code from the mount, metadata from an editable install — see docker/api.Dockerfile.
ENV PYTHONPATH=/workspace/src

COPY VERSION README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --no-deps -e .

# Same identity block as docker/api.Dockerfile; last, so the assertions above ran as root
# against an unmodified environment.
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
