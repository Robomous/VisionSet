// Run with: pnpm test:scripts  (also part of the root `pnpm test`)
//
// No CI job builds the GPU image, and Dependabot moves uv.lock and the image tag in
// separate pull requests, so without this a torch bump breaks that build unseen.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { test } from "node:test";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const read = (...path) => readFileSync(join(ROOT, ...path), "utf8");

function locked(name) {
  const versions = [
    ...read("uv.lock").matchAll(/^\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"/gm),
  ].filter((m) => m[1] === name).map((m) => m[2]);
  assert.equal(versions.length, 1, `expected one ${name} package in uv.lock`);
  return versions[0];
}

test("the GPU base image carries the torch and CUDA versions uv.lock resolves", () => {
  const tag = read("docker", "api-gpu.Dockerfile").match(
    /^ARG TORCH_IMAGE=pytorch\/pytorch:([\d.]+)-cuda([\d.]+)-cudnn\d+-runtime$/m,
  );
  assert.ok(tag, "docker/api-gpu.Dockerfile must default TORCH_IMAGE to a pytorch/pytorch runtime tag");

  const torch = locked("torch");
  const cuda = locked("cuda-toolkit").split(".").slice(0, 2).join(".");
  assert.deepEqual(
    { torch: tag[1], cuda: tag[2] },
    { torch, cuda },
    `set TORCH_IMAGE in docker/api-gpu.Dockerfile to the pytorch/pytorch:${torch}-cuda${cuda}-*-runtime tag, ` +
      "once it is past the cool-down, and rebuild with docker/compose.gpu.yaml",
  );
});
