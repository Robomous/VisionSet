// Run with: pnpm test:scripts  (also part of the root `pnpm test`)
//
// `.github/path-filters.yml` decides which CI jobs a change wakes up, and getting
// it wrong is quiet in both directions: too broad and a `CHANGELOG.md` edit pays
// for a torch download (#867), too narrow and a suite stops running with nothing
// red to read. Neither shows up in a diff — the file looks reasonable either way —
// so the routing is pinned here against named example paths instead.
//
// `scripts/check_ci_path_coverage.mjs` answers the other half: that no tracked
// path falls outside every group. This answers *which* group, for the handful of
// paths whose answer someone would actually notice being wrong.
//
// No YAML parser here either, for the reason `cooldown.test.mjs` gives: the file
// is kept to a subset narrow enough to match by hand, and the checker refuses any
// line outside it.
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const FILTERS = path.join(ROOT, ".github", "path-filters.yml");
const WORKFLOW = path.join(ROOT, ".github", "workflows", "ci.yml");

/** The same subset the coverage checker reads, parsed the same way. */
function groups() {
  const parsed = new Map();
  let current = null;
  for (const line of readFileSync(FILTERS, "utf8").split("\n")) {
    if (line.trim() === "" || line.trimStart().startsWith("#")) continue;
    const header = /^([A-Za-z][A-Za-z0-9_-]*):$/.exec(line);
    if (header) {
      current = header[1];
      parsed.set(current, []);
      continue;
    }
    const entry = /^ {2}- "([^"]+)"$/.exec(line);
    assert.ok(entry, `unparseable line in path-filters.yml: ${line}`);
    parsed.get(current).push(entry[1]);
  }
  return parsed;
}

const fires = (patterns, file) =>
  patterns.some((p) => (p.endsWith("/**") ? file.startsWith(p.slice(0, -2)) : file === p));

/** Which groups a one-file change would set to `true`. */
function groupsFor(file) {
  const hit = [];
  for (const [name, patterns] of groups()) if (fires(patterns, file)) hit.push(name);
  return hit.sort();
}

test("a changelog-only change wakes nothing — the case that motivated this file", () => {
  // #867: this ran the whole suite, twice, because the groups were written as
  // "everything except" and nobody had thought of CHANGELOG.md.
  assert.deepEqual(groupsFor("CHANGELOG.md"), ["inert"]);
});

test("a release-note fragment wakes nothing; repository-wide gates validate it", () => {
  assert.deepEqual(groupsFor("changelog.d/1453.fixed.md"), ["inert"]);
  assert.deepEqual(groupsFor("changelog.d/README.md"), ["inert"]);
});

test("the other root-level prose files are inert too", () => {
  for (const file of [
    "CHANGELOG-0.0.1b5-and-earlier.md",
    "CONTRIBUTING.md",
    "DESIGN.md",
    "AGENTS.md",
    ".editorconfig",
  ]) {
    assert.deepEqual(groupsFor(file), ["inert"], `${file} should wake no job`);
  }
});

test("kernel source wakes Python, the dev image and the agent-plugin job, and neither browser suite", () => {
  // The dev image installs from `src/`, which is how a Python-only change once
  // broke it with no `docker/` file touched — see the `docker` job's comment. The
  // agent-plugin job checks its skills against the tool listing a server built from
  // `src/` serves, so a kernel change can strand a skill too.
  assert.deepEqual(groupsFor("src/visionset/kernel/domain/batch.py"), [
    "agent-plugins",
    "agent-plugins-real",
    "docker",
    "formats",
    "inference",
    "python",
  ]);
});

test("frontend source wakes only the frontend jobs", () => {
  assert.deepEqual(groupsFor("frontend/app/src/main.tsx"), ["dependencies", "frontend"]);
});

test("documentation wakes the docs site and the fast agent-plugin job, and nothing else", () => {
  // The skills link to documentation pages and the fast agent-plugin job checks those
  // links resolve; no Python, frontend or browser suite, and no real-process
  // agent-plugin test, reads a page.
  assert.deepEqual(groupsFor("docs/content/install.md"), ["agent-plugins", "dependencies", "docs", "docs-tests"]);
});

test("these script tests wake the job that actually runs them", () => {
  // `pnpm test:scripts` is the tail of `pnpm test`, which is the *frontend* job's
  // last step — pytest never collects a `.test.mjs`. Routing these to `python`
  // alone would mean editing one of them runs every suite except this one.
  assert.ok(
    groupsFor("tests/scripts/ci_path_filters.test.mjs").includes("frontend"),
    "tests/scripts/** must wake the frontend job, which is where pnpm test:scripts runs",
  );
});

test("a server file a script gate reads wakes the job that runs the gate", () => {
  assert.deepEqual(groupsFor("src/visionset/server/routes/video_imports.py"), [
    "agent-plugins",
    "agent-plugins-real",
    "docker",
    "formats",
    "frontend",
    "inference",
    "python",
  ]);
});

test("the agent-plugin bundle wakes only its own two jobs", () => {
  // The bundle never imports the distribution, so nothing under it can break a
  // Python, frontend or docs check; its own jobs are the only ones with work to do.
  assert.deepEqual(groupsFor("agent-plugins/tools/bundle.py"), ["agent-plugins", "agent-plugins-real"]);
  assert.deepEqual(groupsFor("agent-plugins/metadata.json"), ["agent-plugins", "agent-plugins-real"]);
});

test("the maintainer skills wake only the fast agent-plugin job", () => {
  assert.deepEqual(groupsFor(".agents/skills/dataset-lifecycle-safety/SKILL.md"), ["agent-plugins"]);
});

test("the sync action wakes both agent-plugin jobs, which install through it", () => {
  // `test_bootstrap_real.py` also reads `runtime_closure.py` directly.
  for (const file of [
    ".github/actions/sync-without-runtime/action.yml",
    ".github/actions/sync-without-runtime/runtime_closure.py",
  ]) {
    const hit = groupsFor(file);
    assert.ok(hit.includes("agent-plugins") && hit.includes("agent-plugins-real"), `${file} woke ${hit}`);
  }
});

test("what the repository wheel is built from wakes the real-process agent-plugin job", () => {
  for (const file of ["pyproject.toml", "uv.lock", "VERSION", "LICENSE", "THIRD-PARTY-NOTICES.md"]) {
    assert.ok(groupsFor(file).includes("agent-plugins-real"), `${file} should wake agent-plugins-real`);
  }
});

test("what the skills are checked against wakes the agent-plugin job", () => {
  // The end-user skills must not copy the maintainer skills, must name only tools the
  // served listing offers, and must link only to pages that exist. A change to any of
  // the three can break a skill with no file under `agent-plugins/` touched.
  for (const file of [
    ".agents/skills/dataset-lifecycle-safety/SKILL.md",
    "src/visionset/mcp/annotations.py",
    "docs/content/install.md",
  ]) {
    assert.ok(groupsFor(file).includes("agent-plugins"), `${file} should wake the agent-plugin job`);
  }
});

test("the version file wakes the agent-plugin job, whose manifests carry it", () => {
  assert.ok(groupsFor("VERSION").includes("agent-plugins"));
});

test("the API contract wakes both sides of it", () => {
  // Python regenerates it and fails on drift; the frontend regenerates its client
  // from it and fails on drift. A change here has to face both.
  assert.deepEqual(groupsFor("openapi.json"), ["frontend", "python"]);
});

const ALL_GATED = [
  "agent-plugins",
  "agent-plugins-real",
  "dependencies",
  "docker",
  "docs",
  "docs-tests",
  "formats",
  "frontend",
  "inference",
  "python",
];

test("a README-only change wakes only the documentation-tests group", () => {
  assert.deepEqual(groupsFor("README.md"), ["docs-tests"]);
});

test("this workflow and this file wake everything they gate", () => {
  // A change to the gating itself is the one change that must re-validate every
  // job — otherwise a filter edit is only ever tested by the jobs it did not skip.
  assert.deepEqual(groupsFor(".github/workflows/ci.yml"), ALL_GATED);
  assert.deepEqual(groupsFor(".github/path-filters.yml"), ALL_GATED);
});

test("every group ci.yml reads is one this file defines", () => {
  // A hyphenated group name (`browser-models`) cannot use dot access at all —
  // `needs.changes.outputs.browser-models` is not valid expression syntax — so
  // every read of one is bracketed instead: `needs.changes.outputs['browser-models']`.
  const defined = new Set(groups().keys());
  const read = new Set(
    [
      ...readFileSync(WORKFLOW, "utf8").matchAll(
        /needs\.changes\.outputs(?:\.([a-z]+)|\['([a-z-]+)'\])/g,
      ),
    ].map((m) => m[1] ?? m[2]),
  );
  assert.ok(read.size > 0, "ci.yml reads no group at all — the gating is disconnected");
  for (const name of read) {
    assert.ok(defined.has(name), `ci.yml reads needs.changes.outputs for '${name}', which is not a group`);
  }
});

test("every group this file defines is published by the changes job", () => {
  // A group nobody publishes is a group nobody can read: `needs.changes.outputs.x`
  // resolves to an empty string, every `== 'true'` is false, and the jobs meant to
  // run for it silently stop. `inert` is the deliberate exception. Same dot-vs-bracket
  // split as the read side: a hyphenated name is only ever valid bracketed.
  const workflow = readFileSync(WORKFLOW, "utf8");
  for (const name of groups().keys()) {
    if (name === "inert") continue;
    const accessor = name.includes("-") ? `\\['${name}'\\]` : `\\.${name}`;
    assert.match(
      workflow,
      new RegExp(
        `^\\s{6}${name}: \\$\\{\\{ github\\.event_name != 'pull_request' && 'true' \\|\\| steps\\.filter\\.outputs${accessor} \\}\\}$`,
        "m",
      ),
      `the changes job does not publish an output for the '${name}' group`,
    );
  }
});

/** Each job of ci.yml with its raw text, keyed by job id. */
function jobs() {
  const workflow = readFileSync(WORKFLOW, "utf8");
  const body = workflow.slice(workflow.indexOf("\njobs:\n"));
  return [...body.split(/^(?=  [a-z0-9-]+:\n)/m)]
    .map((text) => ({ id: /^ {2}([a-z0-9-]+):\n/.exec(text)?.[1], text }))
    .filter((job) => job.id);
}

test("a job skipped at the job level fails open and never uses always()", () => {
  // A job skipped by its own `if:` reports "Success", which satisfies a required check;
  // only workflow-level `paths:` leaves one Pending. So a group gate may sit on the job,
  // provided it opens when the changes job failed and does not defeat cancellation.
  for (const { id, text } of jobs()) {
    const condition = /^ {4}if: (.+)$/m.exec(text)?.[1];
    if (condition === undefined) continue;
    assert.doesNotMatch(condition, /always\(\)/, `${id}: use !cancelled(), not always()`);
    if (!condition.includes("needs.changes.outputs")) continue;
    assert.match(
      condition,
      /^\$\{\{ !cancelled\(\) && \(needs\.changes\.result != 'success' \|\| [^()]+\) \}\}$/,
      `${id}: a group-gated job must read exactly !cancelled() && (changes failed || groups): ${condition}`,
    );
  }
});

test("matrix jobs are gated by step, because a skipped matrix job does not report its legs", () => {
  for (const { id, text } of jobs()) {
    if (!/^ {6}matrix:/m.test(text)) continue;
    const condition = /^ {4}if: (.+)$/m.exec(text)?.[1] ?? "";
    assert.ok(!condition.includes("needs.changes.outputs"), `${id}: matrix jobs gate steps, not the job`);
  }
});

test("a job gated at the job level never repeats its whole gate on a step", () => {
  for (const { id, text } of jobs()) {
    const condition = /^ {4}if: \$\{\{ !cancelled\(\) && \((.+)\) \}\}$/m.exec(text)?.[1];
    if (condition === undefined) continue;
    const repeated = [...text.matchAll(/^ {8}if: (.+)$/gm)].filter((m) => m[1] === condition);
    assert.equal(repeated.length, 0, `${id}: the job already skips on this condition`);
  }
});

test("every gated step opens the gate when the changes job failed", () => {
  // Fail open: a broken filter must run the work, not skip it. Every step
  // condition that reads a group has to carry the escape hatch beside it.
  const workflow = readFileSync(WORKFLOW, "utf8");
  const stepIfs = [...workflow.matchAll(/^ {8}if: (.+)$/gm)].map((m) => m[1]);
  const gated = stepIfs.filter((c) => c.includes("needs.changes.outputs"));
  assert.ok(gated.length > 0, "no step reads a group — the gating is disconnected");
  for (const condition of gated) {
    assert.ok(
      condition.includes("needs.changes.result != 'success'"),
      `step condition skips work when the filter itself broke: ${condition}`,
    );
  }
});

// The `main` ruleset's required status contexts (`gh api repos/:owner/:repo/rulesets/<id>`).
// A context no job renders leaves every pull request waiting on a check that never reports;
// two jobs rendering one context would let either answer for the other.
const REQUIRED_CONTEXTS = [
  "path groups",
  "python",
  "frontend",
  "e2e (cli)",
  "e2e (http)",
  "e2e (mcp)",
  "annotator e2e (chromium)",
  "browser cycle (chromium)",
  "OpenAPI contract drift gate",
  "format smoke (ultralytics, pycocotools)",
  "dev image (docker/api.Dockerfile)",
  "wheel (build, install, serve)",
  "30-minute flow (wheel, end to end)",
  "docs site",
  "inference smoke (transformers, torch on cpu)",
  "dependency review",
  "wheel across Python (3.11, ubuntu-latest)",
  "wheel across Python (3.12, ubuntu-latest)",
  "wheel across Python (3.13, ubuntu-latest)",
  "wheel across Python (3.14, ubuntu-latest)",
];

/** The check names a job renders: its `name:`, with each `matrix.<key>` expanded from its strategy. */
function rendered({ id, text }) {
  const name = /^ {4}name: (.+)$/m.exec(text)?.[1] ?? id;
  const strategy = text
    .split("\n    steps:\n")[0]
    .split("\n")
    .filter((line) => !line.trimStart().startsWith("#"))
    .join("\n");
  const unquote = (value) => value.trim().replace(/^"(.*)"$/, "$1");
  const values = (key) => {
    const list = new RegExp(`^ {8}${key}: \\[(.+)\\]$`, "m").exec(strategy);
    if (list) return list[1].split(",").map(unquote);
    return [...strategy.matchAll(new RegExp(`^ {10}- ${key}: (.+)$`, "gm"))].map((m) => unquote(m[1]));
  };
  let names = [name];
  for (const [placeholder, key] of name.matchAll(/\$\{\{ matrix\.([\w-]+) \}\}/g)) {
    const options = values(key);
    assert.ok(options.length > 0, `${id}: no matrix values for ${key}`);
    names = names.flatMap((n) => options.map((v) => n.replace(placeholder, v)));
  }
  return names;
}

test("every required status context is rendered by exactly one job", () => {
  const producers = new Map();
  for (const job of jobs()) for (const name of rendered(job)) producers.set(name, [...(producers.get(name) ?? []), job.id]);
  assert.deepEqual(rendered(jobs().find((j) => j.id === "e2e")), ["e2e (http)", "e2e (cli)", "e2e (mcp)"]);
  for (const context of REQUIRED_CONTEXTS) {
    assert.equal((producers.get(context) ?? []).length, 1, `'${context}' is rendered by: ${producers.get(context) ?? "no job"}`);
  }
});

test("a job that reads the result of the jobs it needs reads every one of them", () => {
  // An aggregator that stands in for a required context must judge all of its parts:
  // one it forgot to read could fail and leave the context green.
  for (const { id, text } of jobs()) {
    if (!/needs(?:\.[a-z0-9-]+|\['[a-z0-9-]+'\])\.result/.test(text.replace(/needs\.changes\.result/g, ""))) continue;
    const needs = /^ {4}needs: (?:\[(.+)\]|(\S+))$/m.exec(text);
    const parts = (needs[1] ?? needs[2]).split(",").map((n) => n.trim()).filter((n) => n !== "changes");
    for (const part of parts) {
      assert.ok(
        text.includes(`needs.${part}.result`) || text.includes(`needs['${part}'].result`),
        `${id} reads some needed results but not ${part}'s`,
      );
    }
    assert.match(text, /^ {4}if: \$\{\{ !cancelled\(\) \}\}$|^ {4}if: \$\{\{ !cancelled\(\) && /m, `${id} must run when a part failed`);
  }
});

test("the coverage checker passes on the tree as committed", () => {
  execFileSync("node", ["scripts/check_ci_path_coverage.mjs"], { cwd: ROOT, stdio: "pipe" });
});

test("security-scans.yml reads exactly the groups security-path-filters.yml defines", () => {
  const source = readFileSync(path.join(ROOT, ".github", "security-path-filters.yml"), "utf8");
  const defined = new Set([...source.matchAll(/^([A-Za-z][A-Za-z0-9_-]*):$/gm)].map((m) => m[1]));
  const workflow = readFileSync(path.join(ROOT, ".github", "workflows", "security-scans.yml"), "utf8");
  const read = new Set([...workflow.matchAll(/steps\.filter\.outputs\.([a-z-]+)/g)].map((m) => m[1]));
  assert.ok(read.size > 0);
  assert.deepEqual([...read].sort(), [...defined].sort());
});

test("the coverage checker refuses glob characters picomatch would interpret", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "cov-"));
  mkdirSync(path.join(dir, ".github"));
  writeFileSync(path.join(dir, "a"), "");
  writeFileSync(path.join(dir, ".github", "security-path-filters.yml"), `s:\n  - "a"\n`);
  execFileSync("git", ["init", "-q"], { cwd: dir });
  execFileSync("git", ["add", "-A"], { cwd: dir });
  const run = (pattern) => {
    writeFileSync(path.join(dir, ".github", "path-filters.yml"), `g:\n  - "a"\n  - ".github/security-path-filters.yml"\n  - "${pattern}"\n`);
    return spawnSync("node", [path.join(ROOT, "scripts", "check_ci_path_coverage.mjs")], {
      encoding: "utf8",
      env: { ...process.env, CI_PATH_COVERAGE_ROOT: dir },
    });
  };
  assert.equal(run("a").status, 0);
  for (const bad of ["a/[id].tsx", "a/{b,c}", "!a", "a?b", "a+b", "@a", "a(b)", "*.md"]) {
    assert.match(run(bad).stderr, /neither 'some\/dir\/\*\*' nor an exact path/, bad);
  }
  assert.match(run("missing.txt").stderr, /match no tracked path/);
});
