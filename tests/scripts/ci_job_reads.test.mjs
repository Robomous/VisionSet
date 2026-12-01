// A job's path groups must cover the repository files its own commands read.
//
// `check_ci_path_coverage.mjs` proves every tracked path is in *some* group; it cannot
// prove it is in the *right* one. A suite that reads `.github/dependabot.yml` while that
// file only wakes another job is skipped exactly when it should have caught the change.
// This test derives, for each job in ci.yml, the files its commands execute, scans them
// for the repository paths they name, and requires each path to fire one of the job's
// groups. It is a heuristic over string literals — strict on purpose; an exception goes
// in ALLOWED with the reason, never in a weaker scan.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const ROOT = path.join(fileURLToPath(new URL("../..", import.meta.url)));
const read = (file) => readFileSync(path.join(ROOT, file), "utf8");
const tracked = execFileSync("git", ["ls-files"], { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean);
const trackedSet = new Set(tracked);

/** `path-filters.yml` parsed with the same narrow grammar the coverage checker uses. */
function groups() {
  const parsed = new Map();
  let current = null;
  for (const line of read(".github/path-filters.yml").split("\n")) {
    if (line.trim() === "" || line.trimStart().startsWith("#")) continue;
    const header = /^([A-Za-z][A-Za-z0-9_-]*):$/.exec(line);
    if (header) parsed.set((current = header[1]), []);
    else parsed.get(current).push(/^ {2}- "([^"]+)"$/.exec(line)[1]);
  }
  return parsed;
}
const GROUPS = groups();
const fires = (patterns, file) =>
  patterns.some((p) => (p.endsWith("/**") ? file.startsWith(p.slice(0, -2)) : file === p));

function jobs() {
  const workflow = read(".github/workflows/ci.yml");
  return workflow
    .slice(workflow.indexOf("\njobs:\n"))
    .split(/^(?=  [a-z0-9-]+:\n)/m)
    .map((text) => ({ id: /^ {2}([a-z0-9-]+):\n/.exec(text)?.[1], text }))
    .filter((job) => job.id);
}

const groupsOf = (text) =>
  [...new Set([...text.matchAll(/needs\.changes\.outputs(?:\.([a-z]+)|\['([a-z-]+)'\])/g)].map((m) => m[1] ?? m[2]))];

const expand = (target) =>
  tracked.filter((f) => f === target || f.startsWith(target.replace(/\/?$/, "/")));

/** The tracked files a job's `run:` commands execute or collect. */
function executed(text) {
  const commands = [...text.matchAll(/^ {8}run: (.+)$/gm)].map((m) => m[1]);
  for (const block of text.matchAll(/^ {8}run: [|>][-+]?\n((?: {10}.*\n|\n)+)/gm)) {
    commands.push(...block[1].replace(/\\\n\s*/g, " ").split("\n"));
  }
  const files = new Set();
  const add = (target, extensions) =>
    expand(target).filter((f) => extensions.test(f)).forEach((f) => files.add(f));
  for (const raw of commands) {
    const line = raw.trim();
    const pytest = /\bpytest\b(.*)$/.exec(line);
    if (pytest) {
      const targets = pytest[1].split(/\s+/).filter((t) => /^(tests|src)\//.test(t));
      for (const t of targets.length ? targets : ["tests"]) add(t.split("::")[0], /\.py$/);
    }
    const listed = /ls (tests\/scripts\/\*\.test\.mjs) \| grep -v((?: -e \S+)+)/.exec(line);
    if (listed) {
      const skip = [...listed[2].matchAll(/-e (\S+)/g)].map((m) => m[1]);
      tracked
        .filter((f) => /^tests\/scripts\/[^/]+\.test\.mjs$/.test(f) && !skip.some((k) => f.includes(k)))
        .forEach((f) => files.add(f));
    }
    for (const m of line.matchAll(/\b(?:node|python3?|bash|sh)\s+(?:--test\s+)?(?:--\S+\s+)*((?:scripts|tests|examples)\/[^\s;&|)]+)/g)) {
      const target = m[1];
      if (target.includes("*")) {
        const re = new RegExp("^" + target.replace(/[.]/g, "\\.").replace(/\*/g, "[^/]*") + "$");
        tracked.filter((f) => re.test(f)).forEach((f) => files.add(f));
      } else add(target, /\.(py|mjs|sh)$/);
    }
    if (/\bpnpm test$/.test(line)) {
      add("frontend", /(\.test\.(ts|tsx|mjs)|\/testing\/.*\.tsx?|_fixture\.ts)$/);
      tracked.filter((f) => /^tests\/scripts\/.*\.test\.mjs$/.test(f)).forEach((f) => files.add(f));
    }
    const filtered = /pnpm --filter @visionset\/([a-z-]+) test/.exec(line);
    if (filtered) add(`frontend/${filtered[1]}`, /\.(ts|tsx|mjs)$/);
  }
  return [...files];
}

const LITERAL = /(["'`])((?:\\.|(?!\1).)*?)\1/g;

/** Repository paths a source file names on lines that read, join or resolve paths. */
function referenced(file) {
  const found = new Set();
  const dir = path.posix.dirname(file);
  for (const line of read(file).split("\n")) {
    if (/^\s*(\/\/|#|\*)/.test(line)) continue;
    const literals = [...line.matchAll(LITERAL)].map((m) => m[2]);
    const candidates = new Set(literals);
    candidates.add(literals.join("/"));
    for (const lit of literals) {
      if (lit.startsWith("./") || lit.startsWith("../")) candidates.add(path.posix.join(dir, lit));
      candidates.add(path.posix.join(dir, lit));
    }
    for (const c of candidates) {
      const clean = path.posix.normalize(c.replace(/^\.\//, "")).replace(/\/$/, "");
      if (!clean || clean.startsWith("..") || clean.includes("*") || clean.includes("${") || clean.includes(" ")) continue;
      if (trackedSet.has(clean) || tracked.some((f) => f.startsWith(clean + "/"))) found.add(clean);
    }
  }
  return found;
}

// `file -> path` -> why a literal naming the path is not a read of it.
const ALLOWED = new Map([
  ["tests/architecture/test_agent_plugins_boundary.py -> agent-plugins", "a name searched for in src/visionset, not read"],
  ["tests/architecture/test_agent_plugins_boundary.py -> agent-plugins/tests", "a name in the docstring"],
  ["tests/browser_models/test_runtime_alignment.py -> package.json", "a tmp_path file the test writes"],
  ["tests/docs/test_doc_snippets.py -> docker", "a dictionary key labelling a fence language"],
  ["tests/packaging/test_installed_metadata.py -> docker", "the docstring says where CI runs it"],
  ["tests/packaging/test_installed_metadata.py -> docker/api.Dockerfile", "the docstring says where CI runs it"],
  ["tests/packaging/test_wheel.py -> workspace-data", "a path the wheel must not contain"],
  ["tests/inference/test_download_size.py -> README.md", "a fake sibling filename"],
  ["tests/inference/test_integrity.py -> tests/kernel/test_capabilities.py", "named in a docstring"],
  ["tests/inference/test_provider_concurrency.py -> tests/kernel/test_concurrency.py", "named in a docstring"],
  ["tests/architecture/test_optional_runtime.py -> tests/architecture/test_kernel_purity.py", "named in a docstring"],
  ["tests/server/test_inference.py -> tests/kernel/test_inference_connections.py", "named in a docstring"],
  ["tests/server/test_inference.py -> tests/architecture/test_capability_reachability.py", "named in a docstring"],
  ["tests/inference/test_simplification_fixture.py -> openapi.json", "named in a docstring"],
  ["tests/inference/test_mask_geometry_fixture.py -> frontend", "a directory prefix of a path now listed"],
  ["tests/inference/test_simplification_fixture.py -> frontend", "a directory prefix of a path now listed"],
  ["tests/tracking/test_tracking_compose_pin.py -> docker", "a directory prefix of docker/compose.yaml"],
  ["tests/tracking/test_tracking_real_server.py -> docker", "a directory prefix of docker/compose.yaml"],
]);

test("every path a job's commands read falls inside that job's groups", () => {
  const violations = [];
  // What an ungated job runs, runs on every change: its reads need no group.
  const always = new Set(jobs().filter((j) => groupsOf(j.text).length === 0).flatMap((j) => executed(j.text)));
  for (const { id, text } of jobs()) {
    const names = groupsOf(text);
    if (names.length === 0) continue;
    for (const name of names) assert.ok(GROUPS.has(name), `${id}: unknown group ${name}`);
    const patterns = names.flatMap((n) => GROUPS.get(n));
    for (const file of executed(text).filter((f) => !always.has(f))) {
      for (const target of referenced(file)) {
        const inside = expand(target).some((f) => fires(patterns, f));
        const reason = ALLOWED.get(`${file} -> ${target}`);
        if (!inside && reason === undefined) violations.push(`${id}: ${file} reads ${target}  (groups: ${names.join(", ")})`);
      }
    }
  }
  assert.deepEqual(violations, [], `\n${violations.join("\n")}\n`);
});

test("the scan would catch the reads this test exists for", () => {
  assert.ok(referenced("tests/scripts/cooldown.test.mjs").has(".github/dependabot.yml"));
  assert.ok(referenced("frontend/annotator/src/core/_fixture.ts").has("tests/fixtures/mask_geometry.json") ||
    [...referenced("frontend/annotator/src/core/_fixture.ts")].some((p) => p.startsWith("tests/fixtures")));
  assert.ok([...referenced("tests/docs/test_doc_snippets.py")].some((p) => p.startsWith("docs/content")));
});
