#!/bin/sh
# Installs the dev stack's Python environment from uv.lock, runtime included. Used by
# api.Dockerfile and api-cpu-inference.Dockerfile; development only.
#
#   install-runtime.sh cpu    everything the lock says, with torch and torchvision from the
#                             PyTorch CPU index (a few hundred MB) instead of PyPI's Linux
#                             wheels, which bundle CUDA (about three gigabytes more)
#   install-runtime.sh lock   everything the lock says, as `pip install visionset` gets it
#
# The versions are the lock's: nothing here restates one. The CPU profile syncs the lock
# without the runtime's closure, then installs that closure from the lock's own export,
# with torch and torchvision alone coming from the CPU index at the lock's versions. The
# closure is derived by runtime_closure.py, the script CI's `sync-without-runtime` action
# runs.
set -eu

profile="${1:?usage: install-runtime.sh cpu|lock}"
python="${UV_PROJECT_ENVIRONMENT:?UV_PROJECT_ENVIRONMENT must name the venv}/bin/python"
closure="$(mktemp)"
requirements="$(mktemp)"

if [ "$profile" = "lock" ]; then
  uv sync --frozen --no-install-project ${VISIONSET_EXTRA:+--extra "$VISIONSET_EXTRA"}
  exit 0
fi
[ "$profile" = "cpu" ] || { echo "install-runtime: unknown profile $profile" >&2; exit 2; }

python3 /tmp/runtime_closure.py uv.lock >"$closure"
set --
while read -r name; do set -- "$@" --no-install-package "$name"; done <"$closure"
uv sync --frozen --no-install-project ${VISIONSET_EXTRA:+--extra "$VISIONSET_EXTRA"} "$@"

# The lock's pins for the closure, markers intact so uv evaluates them for this machine.
# The CUDA and Triton packages exist only to serve the PyPI Linux torch and are left out.
uv export --frozen --no-emit-project --no-hashes --no-header --no-annotate -o "$requirements"
awk -v closure="$closure" '
  BEGIN { while ((getline name < closure) > 0) wanted[name] = 1 }
  { split($0, parts, /[=; ]/); name = parts[1] }
  (name in wanted) && name !~ /^(nvidia-|cuda-|triton$)/ { print }
' "$requirements" >"$requirements.runtime"
grep -E '^(torch|torchvision)==' "$requirements.runtime" >"$requirements.torch"
grep -vE '^(torch|torchvision)==' "$requirements.runtime" >"$requirements.rest"

# `unsafe-best-match` because `first-index` takes every package the CPU index mirrors
# (numpy, tqdm, ...) at whatever copy it holds, off the lock's versions. The CPU torch
# still wins: `2.15.0+cpu` sorts above PyPI's `2.15.0`.
uv pip install --python "$python" --no-deps -r "$requirements.rest"
uv pip install --python "$python" --no-deps \
  --extra-index-url https://download.pytorch.org/whl/cpu \
  --index-strategy unsafe-best-match \
  -r "$requirements.torch"

"$python" - <<'PY'
import sys

import accelerate, huggingface_hub, torch, torchvision, transformers  # noqa: F401, E401

print("install-runtime:", sys.executable, "torch", torch.__version__)
if sys.platform == "linux":
    assert torch.__version__.endswith("+cpu"), torch.__version__
PY
