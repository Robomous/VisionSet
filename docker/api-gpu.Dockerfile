# The dev stack's api image, GPU variant; used only by docker/compose.gpu.yaml. Dev only.
#
# A separate Dockerfile because CUDA torch is most of an image, not a package added to one:
# starting from a base that already holds it is a shared pull instead of ~4 GB of wheels
# on every cache miss. The tag matches the torch/CUDA pair uv.lock resolves, and the build
# fails if its torch is not the lock's, so a lock bump that outruns the tag is a red build
# rather than a silent second torch. For a host whose driver is too old for CUDA 13, take a
# tag built against an older CUDA that carries the same torch version:
#
#   docker compose -f docker/compose.yaml -f docker/compose.gpu.yaml build \
#     --build-arg TORCH_IMAGE=pytorch/pytorch:<torch version>-cuda<older>-cudnn9-runtime
ARG TORCH_IMAGE=pytorch/pytorch:2.15.0-cuda13.2-cudnn9-runtime
FROM ${TORCH_IMAGE}

# Pinned to the uv the default image currently carries, so both read uv.lock the same way.
COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

WORKDIR /workspace

COPY pyproject.toml uv.lock ./

# One extra from uv.lock to add, e.g. `mlflow` (docker/compose.mlflow.yaml); none by default.
ARG VISIONSET_EXTRA=""

# No venv: uv does not count a venv's inherited system site-packages as installed, so it
# would reinstall the torch the base already has. `--break-system-packages` is what PEP 668
# requires to install into Ubuntu's interpreter.
#
# The lock decides every version, the runtime's included. It is exported whole and then
# stripped of what the base image already provides: torch itself and the CUDA wheels PyPI's
# Linux torch drags along, which would be a second copy. `--no-deps` because the export is
# already the complete set.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv export --frozen --no-emit-project --no-hashes --no-header --no-annotate \
      ${VISIONSET_EXTRA:+--extra "$VISIONSET_EXTRA"} -o /tmp/requirements.txt \
    && grep -vE '^(torch==|nvidia-|cuda-|triton)' /tmp/requirements.txt > /tmp/requirements.gpu.txt \
    && uv pip install --system --break-system-packages --no-deps -r /tmp/requirements.gpu.txt \
    && want="$(sed -n "/'linux'/s/^torch==\([^ ]*\) .*/\1/p" /tmp/requirements.txt | head -n 1)" \
    && python3 -c "import sys, torch; want = sys.argv[1]; \
assert torch.__version__.split('+')[0] == want, f'base image has torch {torch.__version__}, uv.lock has {want}: bump TORCH_IMAGE'" "$want"

# Code from the mount, metadata from an editable install — see docker/api.Dockerfile.
ENV PYTHONPATH=/workspace/src

COPY VERSION README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --system --break-system-packages --no-deps -e .

# Same identity block as docker/api.Dockerfile. `-o` matters here: Ubuntu ships an
# `ubuntu` user at uid 1000.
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
