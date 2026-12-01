#!/usr/bin/env bash
# Verifies the actual npm tarballs of the three published packages, `@visionset/annotator`,
# `@visionset/media` and `@visionset/ui-core` — not the workspace `dist/`, which every other
# check reaches through a pnpm symlink and an already-built declaration file. #839: `tsc` with
# `moduleResolution: "bundler"` emitted extensionless relative specifiers that
# only a bundler resolves; Node's own ESM resolver does not. This packs the tarballs and
# installs them in a lone project outside the workspace — no
# `pnpm-workspace.yaml` above it, so nothing here can resolve a package any way
# other than how installing these tarballs for real would.
#
# `@visionset/browser-inference` is private and ships only inside the app bundle in the
# wheel. It is packed here as well, because the packed tree is where its worker, ORT runtime
# and Node-importable core entry are checked with nothing from the workspace beside them.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

cd "$root"
# Built here rather than assumed fresh: a stale or missing `dist/` would let
# `pnpm pack` package yesterday's build and this script report a false pass —
# the one failure mode that would defeat the point of it.
#
# Dependency order — annotator and media are independent leaves, ui-core depends
# on both (`workspace:*`) and so is built and packed last.
pnpm --filter @visionset/annotator build >/dev/null
pnpm --filter @visionset/media build >/dev/null
pnpm --filter @visionset/ui-core build >/dev/null
# Independent of all three: it depends on no workspace package at all.
pnpm --filter @visionset/browser-inference build >/dev/null
pnpm --filter @visionset/annotator pack --pack-destination "$work" >/dev/null
pnpm --filter @visionset/media pack --pack-destination "$work" >/dev/null
pnpm --filter @visionset/ui-core pack --pack-destination "$work" >/dev/null
pnpm --filter @visionset/browser-inference pack --pack-destination "$work" >/dev/null

annotator_tgz=$(ls "$work"/visionset-annotator-*.tgz)
media_tgz=$(ls "$work"/visionset-media-*.tgz)
ui_core_tgz=$(ls "$work"/visionset-ui-core-*.tgz)
inference_tgz=$(ls "$work"/visionset-browser-inference-*.tgz)

# `new URL('./worker.js', import.meta.url)` in the mediabunny adapter fails silently
# at runtime if a packaging change ever drops the worker file from the tarball —
# there is no import error to catch it, just a browser that never starts decoding.
# Asserted on the packed bytes, not the workspace `dist/`, for the same reason the
# whole script exists.
media_listing=$(tar -tzf "$media_tgz")
for wanted in "package/dist/mediabunny/worker.js" "package/THIRD-PARTY-NOTICES.md"; do
  if ! grep -qx "$wanted" <<<"$media_listing"; then
    echo "error: @visionset/media tarball is missing $wanted" >&2
    exit 1
  fi
done
echo "@visionset/media tarball carries dist/mediabunny/worker.js and THIRD-PARTY-NOTICES.md"

# Same failure mode, one step worse. `@visionset/browser-inference` resolves its worker
# with `new URL('./worker.js', import.meta.url)` *and* points ONNX Runtime at the WASM
# artifacts copied beside it, so a packaging change can drop either and leave an install
# that succeeds, type-checks and then 404s on first use. The `.asyncify` pair is what
# ORT's WebGPU build actually loads — the `.jsep` pair looks equally plausible and is
# not what it asks for, which is exactly why this names the files rather than a glob.
inference_listing=$(tar -tzf "$inference_tgz")
for wanted in \
  "package/dist/browser/worker.js" \
  "package/dist/browser/ort/ort-wasm-simd-threaded.asyncify.mjs" \
  "package/dist/browser/ort/ort-wasm-simd-threaded.asyncify.wasm" \
  "package/THIRD-PARTY-NOTICES.md" \
  "package/LICENSES/onnxruntime-MIT.txt"; do
  if ! grep -qx "$wanted" <<<"$inference_listing"; then
    echo "error: @visionset/browser-inference tarball is missing $wanted" >&2
    exit 1
  fi
done
echo "@visionset/browser-inference tarball carries its worker, both ORT artifacts, THIRD-PARTY-NOTICES.md and the upstream MIT license text"

# The export pipeline runs entirely outside this package; nothing it produces should
# ever ride along in the npm tarball. A `.onnx` or `.pt` here would mean the package
# grew a dependency on a build artifact rather than staying a pure runtime.
model_artifact_pattern='^package/.*\.(onnx|pt)$'

# A guard that has never seen the thing it guards against is a guard nobody has tested,
# and this one protects against shipping tens of megabytes of weights to every consumer.
# The real listing has never contained a model artifact and — if everything is working —
# never will, so it cannot demonstrate that the pattern discriminates. These can. They
# share the pattern variable with the check below rather than restating it, because a
# copy of a regex is a copy that drifts, and a drifted copy would prove the wrong thing.
for decoy in \
  "package/model-artifacts/efficientsam-ti/encoder.onnx" \
  "package/dist/browser/decoder.onnx" \
  "package/weights/efficient_sam_vitt.pt"; do
  if ! grep -qE "$model_artifact_pattern" <<<"$decoy"; then
    echo "error: the model-artifact guard no longer catches $decoy" >&2
    exit 1
  fi
done
# And it must not fire on what the package legitimately ships, or it would be a guard
# nobody could keep green and somebody would eventually delete.
for allowed in \
  "package/dist/browser/worker.js" \
  "package/dist/browser/ort/ort-wasm-simd-threaded.asyncify.wasm" \
  "package/README.md"; do
  if grep -qE "$model_artifact_pattern" <<<"$allowed"; then
    echo "error: the model-artifact guard falsely flags $allowed" >&2
    exit 1
  fi
done

if grep -qE "$model_artifact_pattern" <<<"$inference_listing"; then
  echo "error: @visionset/browser-inference tarball carries a model artifact" >&2
  exit 1
fi
echo "@visionset/browser-inference tarball carries no model weights (guard proved against three decoys)"

# The annotator root is headless: it must install and evaluate with no `react` anywhere
# in the tree. `react` is an optional peer, so a root import that reaches for it breaks
# every non-React embedder — and the React-carrying consumer below cannot notice,
# because it has `react` installed.
headless="$work/headless"
mkdir -p "$headless"
cd "$headless"
cat > package.json <<JSON
{
  "name": "visionset-headless-consumer",
  "private": true,
  "type": "module",
  "dependencies": {
    "@visionset/annotator": "file:$annotator_tgz"
  }
}
JSON
cat > pnpm-workspace.yaml <<YAML
packages:
  - "."
YAML
pnpm install --no-frozen-lockfile --reporter=silent
if [ -e node_modules/react ] || [ -e node_modules/.pnpm/node_modules/react ]; then
  echo "error: react was installed for a consumer of @visionset/annotator alone" >&2
  exit 1
fi
cat > headless-check.mjs <<'JS'
import assert from "node:assert";
import { shapesFromMask } from "@visionset/annotator";
const mask = { width: 1, height: 1, mask: Uint8Array.from([1]) };
assert.equal(shapesFromMask(mask, { allowed: ["bbox"] }).length, 1);
console.log("Node ESM import OK without react: @visionset/annotator (root, shapesFromMask)");
JS
node headless-check.mjs
cd "$work"

consumer="$work/consumer"
mkdir -p "$consumer"
cd "$consumer"

cat > package.json <<JSON
{
  "name": "visionset-package-consumer",
  "private": true,
  "type": "module",
  "dependencies": {
    "@visionset/annotator": "file:$annotator_tgz",
    "@visionset/media": "file:$media_tgz",
    "@visionset/ui-core": "file:$ui_core_tgz",
    "@visionset/browser-inference": "file:$inference_tgz",
    "react": "^19.3.0",
    "react-dom": "^19.3.0",
    "tailwindcss": "^4.3.3"
  },
  "devDependencies": {
    "typescript": "^6.0.3",
    "@types/react": "^19.3.0"
  }
}
JSON

# A lone `pnpm-workspace.yaml` (`overrides:` moved out of package.json's
# `pnpm` key as of pnpm 10 — the root one uses the same field) forces ui-core's
# own `@visionset/annotator` and `@visionset/media` dependencies (pnpm rewrote
# `workspace:*` to a concrete version when it packed) onto the same two
# tarballs, rather than letting resolution reach those versions on the real
# registry — the point is testing what was just built, not what is already
# published.
#
# `allowBuilds` repeats the repository's own answer rather than inheriting it — this
# project deliberately has no workspace root above it. Without the line pnpm stops with
# ERR_PNPM_IGNORED_BUILDS for `protobufjs`, which arrives under `onnxruntime-web`; with a
# different answer the fixture would be installing something the repository does not.
cat > pnpm-workspace.yaml <<YAML
packages:
  - "."
allowBuilds:
  protobufjs: false
overrides:
  "@visionset/annotator": "file:$annotator_tgz"
  "@visionset/media": "file:$media_tgz"
YAML

pnpm install --no-frozen-lockfile --reporter=silent

# `ui-core` reaching back into the workspace for `@visionset/media` (or
# `@visionset/annotator`) instead of the tarball just installed would still pass
# every other check here — the import would resolve, just to the wrong bytes.
# `realpath` catches that: none of the three may resolve inside this repository.
for pkg in "@visionset/annotator" "@visionset/media" "@visionset/ui-core" "@visionset/browser-inference"; do
  resolved=$(node -e "console.log(require('node:fs').realpathSync(require('node:path').join('node_modules', process.argv[1])))" "$pkg")
  case "$resolved" in
    "$root"/*)
      echo "error: $pkg resolved into the workspace at $resolved instead of its tarball" >&2
      exit 1
      ;;
  esac
done
echo "no dependency resolved back into the workspace"

cat > esm-check.mjs <<'JS'
import assert from "node:assert";
import "@visionset/annotator";
import "@visionset/annotator/react";
import "@visionset/ui-core";
// The core entrypoint on its own: plain Node has no browser globals, so an
// import that touches one (window, document, self, …) throws here rather than
// merely at type-check time.
import "@visionset/media";
// Same reasoning, and the reason this package splits its entry points at all: the core
// entry must evaluate where there is no Worker and no navigator.
import "@visionset/browser-inference";
import { EFFICIENT_SAM_TI } from "@visionset/browser-inference";
if (EFFICIENT_SAM_TI.maxPoints !== 6) throw new Error("core entry lost the model constants");

// Mask -> geometry: a real call, not just a resolved symbol — proves the
// kernel's pipeline still runs correctly from the packed tarball in plain Node.
const { shapesFromMask } = await import("@visionset/annotator");
const mask = { width: 3, height: 3, mask: Uint8Array.from([0, 0, 0, 0, 1, 1, 0, 1, 1]) };
const shaped = shapesFromMask(mask, { allowed: ["bbox"] });
assert.deepEqual(shaped, [{ geometry: { type: "bbox", x: 1, y: 1, width: 2, height: 2 }, contour: [] }]);
const outlined = shapesFromMask(mask, { allowed: ["polygon"], tolerance: 1 });
assert.equal(outlined[0].geometry.type, "polygon");

console.log(
  "Node ESM import OK: @visionset/annotator (core, shapesFromMask), @visionset/ui-core, @visionset/media (core), @visionset/browser-inference (core, EFFICIENT_SAM_TI)",
);
JS
node esm-check.mjs

# `moduleResolution: "nodenext"` here is correct for this fixture — it *is* a
# plain Node consumer — and unrelated to what our own source tree uses. Both
# `@visionset/media` entrypoints are checked: the core (`.`) and the browser
# adapter subpath (`./mediabunny`, type-only here — it is never imported at
# runtime by a plain Node consumer).
cat > tsconfig.json <<'JSON'
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "nodenext",
    "moduleResolution": "nodenext",
    "strict": true,
    "jsx": "react-jsx",
    "types": ["react"],
    "noEmit": true
  },
  "include": ["ts-check.ts"]
}
JSON

cat > ts-check.ts <<'TS'
import { shapesFromMask, type BinaryMask, type ShapedGeometry } from "@visionset/annotator";
import { AnnotatorStore } from "@visionset/annotator";
import { useAnnotatorSnapshot } from "@visionset/annotator/react";
import "@visionset/ui-core";
import "@visionset/media";
import type { MediabunnyVideoMaterializer } from "@visionset/media/mediabunny";
// Both entry points, and the split between them: the runtime's *type* is on the core
// entry, and only `createInferenceRuntime` — the one thing that needs a browser — is
// behind `/browser`. A consumer naming the type in a Node build must not have to reach
// for the half that starts a worker.
import type { BrowserInferenceRuntime } from "@visionset/browser-inference";
import type { createInferenceRuntime } from "@visionset/browser-inference/browser";
// The model surface: types from the core entry, the runtime factory from `/browser` —
// same split as `BrowserInferenceRuntime`/`createInferenceRuntime` above, and for the
// same reason.
import type {
  PixelImage, PointPrompt, PreparedImage, PromptableSegmentationRuntime, RawSegmentation,
} from "@visionset/browser-inference";
import type { createEfficientSamRuntime } from "@visionset/browser-inference/browser";
export type { MediabunnyVideoMaterializer, BrowserInferenceRuntime };
export type CreateInferenceRuntime = typeof createInferenceRuntime;
export type {
  PixelImage, PointPrompt, PreparedImage, PromptableSegmentationRuntime, RawSegmentation,
};
export type CreateEfficientSamRuntime = typeof createEfficientSamRuntime;

const packedMask: BinaryMask = { width: 1, height: 1, mask: new Uint8Array([1]) };
const packedShaped: readonly ShapedGeometry[] = shapesFromMask(packedMask, { allowed: ["bbox"] });
void packedShaped;

// A store built from the root must be accepted by the adapter's hook: if the two entries
// each carried their own copy of the declarations, the private members would differ.
declare const rootStore: AnnotatorStore;
export const snapshotFromRootStore = () => useAnnotatorSnapshot(rootStore);

type Equal<Left, Right> =
  (<Value>() => Value extends Left ? 1 : 2) extends
  (<Value>() => Value extends Right ? 1 : 2)
    ? true
    : false;
type Assert<Condition extends true> = Condition;
type _ShapesFromMaskReturnsReadonly = Assert<
  Equal<ReturnType<typeof shapesFromMask>, readonly ShapedGeometry[]>
>;
TS

pnpm exec tsc -p tsconfig.json
echo "TypeScript consumer resolved @visionset/annotator (shapesFromMask, BinaryMask, ShapedGeometry), @visionset/ui-core, @visionset/media, @visionset/media/mediabunny, @visionset/browser-inference, @visionset/browser-inference/browser and the EfficientSAM model surface under nodenext OK"
