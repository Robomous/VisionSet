// Run with: pnpm test:scripts
//
// `scripts/build_dist.sh` is the one release build, and what it promises is an
// order and a set of refusals — install, compile, bundle, validate, build, digest —
// that a real build proves only slowly and only on the happy path. These tests run
// a copy of the script against a fake `pnpm` that records what it was asked, so the
// failure paths cost milliseconds and no network.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { chmodSync, cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

const INDEX_OK = '<script src="/app/assets/index.js"></script>';

function sandbox({ failOn = "", index = INDEX_OK } = {}) {
  const dir = mkdtempSync(path.join(os.tmpdir(), "build-dist-"));
  mkdirSync(path.join(dir, "scripts"));
  mkdirSync(path.join(dir, "bin"));
  mkdirSync(path.join(dir, "src/visionset/_static"), { recursive: true });
  cpSync(path.join(repo, "scripts/build_dist.sh"), path.join(dir, "scripts/build_dist.sh"));
  writeFileSync(
    path.join(dir, "scripts/cooldown.sh"),
    '#!/usr/bin/env bash\necho "cooldown $*" >> "$LOG"\nmkdir -p dist\ntouch dist/v-1.whl dist/v-1.tar.gz\n',
  );
  writeFileSync(
    path.join(dir, "bin/pnpm"),
    `#!/usr/bin/env bash
echo "pnpm $* CI=\${CI-unset}" >> "$LOG"
if [[ "$*" == *"${failOn}"* && -n "${failOn}" ]]; then exit 7; fi
if [[ "$1" == "bundle:static" ]]; then
  printf '%s' '${index}' > src/visionset/_static/index.html
fi
`,
  );
  chmodSync(path.join(dir, "bin/pnpm"), 0o755);
  return dir;
}

function run(dir, { pathOverride } = {}) {
  const log = path.join(dir, "log");
  writeFileSync(log, "");
  const result = spawnSync("/bin/bash", [path.join(dir, "scripts/build_dist.sh")], {
    encoding: "utf8",
    env: {
      PATH: pathOverride ?? `${path.join(dir, "bin")}:${process.env.PATH}`,
      LOG: log,
      HOME: dir,
    },
  });
  return { ...result, steps: readFileSync(log, "utf8").trim().split("\n").filter(Boolean) };
}

function withSandbox(options, body) {
  const dir = sandbox(options);
  try {
    body(dir);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

test("the install runs first, frozen and non-interactive, then the build in order", () => {
  withSandbox({}, (dir) => {
    const r = run(dir);
    assert.equal(r.status, 0, r.stderr);
    assert.deepEqual(r.steps, [
      "pnpm install --frozen-lockfile CI=true",
      "pnpm -r build CI=unset",
      "pnpm bundle:static CI=unset",
      "cooldown uv build",
    ]);
    assert.match(readFileSync(path.join(dir, "dist/SHA256SUMS"), "utf8"), /v-1\.whl\n.*v-1\.tar\.gz/);
  });
});

test("a failed install stops the build before anything is compiled", () => {
  withSandbox({ failOn: "install" }, (dir) => {
    const r = run(dir);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /pnpm install --frozen-lockfile failed/);
    assert.deepEqual(r.steps, ["pnpm install --frozen-lockfile CI=true"]);
  });
});

test("a failed frontend build stops before the bundle and the wheel", () => {
  withSandbox({ failOn: "-r build" }, (dir) => {
    const r = run(dir);
    assert.notEqual(r.status, 0);
    assert.deepEqual(r.steps.map((s) => s.split(" CI=")[0]), ["pnpm install --frozen-lockfile", "pnpm -r build"]);
  });
});

test("a missing pnpm is a named error, not a command-not-found", () => {
  withSandbox({}, (dir) => {
    const bare = path.join(dir, "bare");
    mkdirSync(bare);
    for (const tool of ["dirname", "grep", "rm", "ls"]) {
      symlinkSync(execFileSync("which", [tool], { encoding: "utf8" }).trim(), path.join(bare, tool));
    }
    const r = run(dir, { pathOverride: bare });
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /pnpm is not on PATH/);
    assert.deepEqual(r.steps, []);
  });
});

test("a bundle without the /app/ base is refused before the wheel is built", () => {
  withSandbox({ index: '<script src="/assets/index.js"></script>' }, (dir) => {
    const r = run(dir);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /does not reference \/app\/assets/);
    assert.ok(!r.steps.some((s) => s.startsWith("cooldown")));
  });
});

test("a bundle step that produced no index is refused", () => {
  withSandbox({ failOn: "" }, (dir) => {
    writeFileSync(path.join(dir, "bin/pnpm"), '#!/usr/bin/env bash\necho "pnpm $*" >> "$LOG"\n', { mode: 0o755 });
    const r = run(dir);
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /index\.html is missing/);
    assert.ok(!r.steps.some((s) => s.startsWith("cooldown")));
  });
});
