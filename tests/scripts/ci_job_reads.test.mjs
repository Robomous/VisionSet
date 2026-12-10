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
const directories = new Set(tracked.flatMap((f) => f.split("/").slice(0, -1).map((_, n, parts) => parts.slice(0, n + 1).join("/"))));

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

/** Groups a condition wakes on; `group != 'true'` is a negation and does not count. */
function groupsOf(condition = "") {
  const names = new Set();
  for (const m of condition.matchAll(/needs\.changes\.outputs(?:\.([a-z]+)|\['([a-z-]+)'\])( != 'true')?/g)) {
    if (!m[3]) names.add(m[1] ?? m[2]);
  }
  return [...names];
}

const expand = (target) =>
  tracked.filter((f) => f === target || f.startsWith(target.replace(/\/?$/, "/")));

/** `run:` commands in a chunk of workflow text, at any indent, block scalars included. */
function commandsOf(chunk) {
  const lines = chunk.split("\n");
  const commands = [];
  for (let i = 0; i < lines.length; i += 1) {
    const m = /^(\s*)(?:- )?run: (.*)$/.exec(lines[i]);
    if (!m) continue;
    if (/^[|>][-+]?$/.test(m[2])) {
      const body = [];
      while (i + 1 < lines.length && (lines[i + 1].trim() === "" || /^\s*/.exec(lines[i + 1])[0].length > m[1].length)) {
        body.push(lines[(i += 1)]);
      }
      commands.push(...body.join("\n").replace(/\\\n\s*/g, " ").split("\n"));
    } else commands.push(m[2]);
  }
  return commands.map((c) => c.replace(/\$GITHUB_WORKSPACE\/|\$\{\{ github\.workspace \}\}\//g, "").trim());
}

const packageJson = (dir) => {
  try {
    return JSON.parse(read(path.posix.join(dir, "package.json")));
  } catch {
    return null;
  }
};

/** The package directories a `pnpm` invocation addresses. */
function pnpmDirs(line) {
  const filter = /--filter @visionset\/([a-z-]+)/.exec(line);
  if (filter) return [`frontend/${filter[1]}`];
  const dir = /--dir (\S+)/.exec(line);
  if (dir) return [dir[1]];
  if (/\s-r\s|--recursive/.test(line)) return tracked.filter((f) => /^frontend\/[^/]+\/package\.json$/.test(f)).map(path.posix.dirname);
  return ["."];
}

/** What a vitest run loads: the test files and the helpers and fixtures they import. */
const VITEST_FILES = /(\.test\.(ts|tsx|mjs)|\/testing\/.*\.tsx?|_fixture\.ts)$/;

/** Tracked files a `run:` command executes or collects. */
function filesOf(line, depth = 0) {
  const files = new Set();
  const add = (target, extensions) => expand(target).filter((f) => extensions.test(f)).forEach((f) => files.add(f));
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
  for (const m of line.matchAll(/\b(?:node|python3?|bash|sh)\s+(?:--test\s+)?(?:--\S+\s+)*["']?((?:scripts|tests|examples)\/[^\s;&|)"']+)/g)) {
    const target = m[1];
    if (target.includes("*")) {
      const re = new RegExp("^" + target.replace(/[.]/g, "\\.").replace(/\*/g, "[^/]*") + "$");
      tracked.filter((f) => re.test(f)).forEach((f) => files.add(f));
    } else add(target, /\.(py|mjs|sh)$/);
  }
  if (/\bpnpm test$/.test(line)) {
    add("frontend", VITEST_FILES);
    tracked.filter((f) => /^tests\/scripts\/.*\.test\.mjs$/.test(f)).forEach((f) => files.add(f));
  } else {
    const pnpm = /\bpnpm\s+((?:(?:-r|--recursive|--filter\s+\S+|--dir\s+\S+|--if-present)\s+)*)(?:run\s+)?([A-Za-z][\w:-]*)(?:\s+--[\w-]+(?:=\S+)?)*\s*$/.exec(line);
    if (pnpm && depth < 3 && !/^(install|exec|dlx|add|audit|sbom|store)$/.test(pnpm[2])) {
      for (const dir of pnpmDirs(pnpm[0])) {
        const script = packageJson(dir)?.scripts?.[pnpm[2]];
        if (script === undefined) continue;
        for (const part of script.split(/&&|;/).map((c) => c.trim())) {
          filesOf(part, depth + 1).forEach((f) => files.add(f));
          const base = dir === "." ? "frontend" : dir;
          if (/\bvitest\b/.test(part)) add(base, VITEST_FILES);
          if (/\bplaywright\b/.test(part)) add(base, /\.spec\.(ts|tsx)$/);
        }
      }
    }
  }
  return files;
}

/** One level of Python imports inside the repository, and the conftest.py files above a test. */
function companions(file) {
  const extra = new Set();
  if (!file.endsWith(".py")) return extra;
  const dir = path.posix.dirname(file);
  const resolve = (module) => {
    const rel = module.replace(/\./g, "/");
    for (const candidate of [`${rel}.py`, `${rel}/__init__.py`]) if (trackedSet.has(candidate)) extra.add(candidate);
  };
  for (const m of read(file).matchAll(/^\s*(?:from|import)\s+((?:scripts|tests)(?:\.\w+)*)/gm)) resolve(m[1]);
  for (const m of read(file).matchAll(/^\s*from\s+(\.+)(\w[\w.]*)?\s+import/gm)) {
    const base = path.posix.join(dir, ...Array(m[1].length - 1).fill(".."));
    if (m[2]) resolve(path.posix.join(base, m[2]).replace(/\//g, "."));
  }
  for (let d = dir; d.startsWith("tests"); d = path.posix.dirname(d)) {
    if (trackedSet.has(`${d}/conftest.py`)) extra.add(`${d}/conftest.py`);
  }
  return extra;
}

/**
 * Every (job, step) unit: the groups that wake it and the files its commands execute.
 * A step with its own gate is judged by that gate; otherwise by the job's. A job's
 * header (matrix commands) is judged by the job's gate or the union of its steps'.
 * No groups at all means the unit runs on every change.
 */
function units() {
  const result = [];
  for (const { id, text } of jobs()) {
    const jobIf = /^ {4}if: (.+)$/m.exec(text)?.[1] ?? "";
    if (/github\.event_name == 'workflow_dispatch'/.test(jobIf)) continue;
    const [header, ...steps] = text.split(/\n(?= {6}- )/);
    const jobGroups = groupsOf(jobIf);
    const stepGroups = steps.map((step) => groupsOf(/^ {8}if: (.+)$/m.exec(step)?.[1]));
    const wake = (groups) => (groups.length ? groups : jobGroups);
    const make = (name, chunk, groups) => {
      const files = new Set();
      for (const command of commandsOf(chunk)) filesOf(command).forEach((f) => files.add(f));
      [...files].forEach((f) => companions(f).forEach((c) => files.add(c)));
      result.push({ job: id, name, groups, files: [...files] });
    };
    make("header", header.split("\n").filter((l) => !/^ {4}if: /.test(l)).join("\n"), jobGroups.length ? jobGroups : [...new Set(stepGroups.flat())]);
    steps.forEach((step, n) => make(`step ${n + 1}`, step, wake(stepGroups[n])));
  }
  return result;
}

const LITERAL = /(["'`])((?:\\.|(?!\1).)*?)\1/g;
const PYTHON_LITERAL = /(["'])((?:\\.|(?!\1).)*?)\1/g;

/** Repository paths a source file names on lines that read, join or resolve paths. */
function referenced(file) {
  const found = new Set();
  const dir = path.posix.dirname(file);
  for (const line of read(file).split("\n")) {
    if (/^\s*(\/\/|#|\*)/.test(line)) continue;
    const literals = [...line.matchAll(file.endsWith(".py") ? PYTHON_LITERAL : LITERAL)].map((m) => m[2]);
    const lineFound = new Set();
    const candidates = new Set(literals);
    candidates.add(literals.join("/"));
    for (const lit of literals) {
      if (lit.startsWith("./") || lit.startsWith("../")) candidates.add(path.posix.join(dir, lit));
      candidates.add(path.posix.join(dir, lit));
    }
    for (const c of candidates) {
      const clean = path.posix.normalize(c.replace(/^\.\//, "")).replace(/\/$/, "");
      if (!clean || clean.startsWith("..") || clean.includes("*") || clean.includes("${") || clean.includes(" ")) continue;
      if (trackedSet.has(clean) || (directories.has(clean) && clean.includes("/"))) lineFound.add(clean);
    }
    // A directory named on a line that goes on to name something inside it is a path
    // component, not a read of the whole directory.
    for (const f of lineFound) if (![...lineFound].some((g) => g.startsWith(f + "/"))) found.add(f);
  }
  return found;
}

// A single-segment directory literal ("docker", "src") is a word, not a read, and is ignored.
// `job | file -> path` -> why a literal naming the path is not a read of it.
const ALLOWED = new Map([
  ["python | tests/browser_models/test_runtime_alignment.py -> package.json", "a tmp_path file the test writes"],
  ["python | tests/inference/test_download_size.py -> README.md", "a fake sibling filename"],
  ["inference-smoke | tests/inference/test_download_size.py -> README.md", "a fake sibling filename"],
  ["python | tests/inference/test_backend_manifests.py -> README.md", "an unlisted file the test writes into a fake hub cache"],
  ["inference-smoke | tests/inference/test_backend_manifests.py -> README.md", "an unlisted file the test writes into a fake hub cache"],
  ["python | tests/formats/test_classification_dir.py -> README.md", "a file the test writes into tmp_path"],
  ["python | tests/inference/test_owl_provider.py -> README.md", "a fake sibling filename"],
  ["inference-smoke | tests/inference/test_owl_provider.py -> README.md", "a fake sibling filename"],
]);

const covers = (patterns, target) => expand(target).every((f) => fires(patterns, f));

test("every path a unit's commands read is covered by a unit that runs the same file", () => {
  const all = units();
  const patternsOf = (u) => (u.groups.length === 0 ? null : u.groups.flatMap((n) => GROUPS.get(n)));
  for (const u of all) for (const n of u.groups) assert.ok(GROUPS.has(n), `${u.job}: unknown group ${n}`);
  const runners = new Map();
  for (const u of all) for (const f of u.files) runners.set(f, [...(runners.get(f) ?? []), u]);

  const violations = [];
  const used = new Set();
  for (const u of all) {
    if (u.groups.length === 0) continue;
    for (const file of u.files) {
      for (const target of referenced(file)) {
        const ok = runners.get(file).some((r) => {
          const patterns = patternsOf(r);
          return patterns === null || covers(patterns, target);
        });
        if (ok) continue;
        const key = `${u.job} | ${file} -> ${target}`;
        if (ALLOWED.has(key)) used.add(key);
        else violations.push(`${key}  (groups: ${u.groups.join(", ")})`);
      }
    }
  }
  assert.deepEqual([...new Set(violations)], [], `\n${[...new Set(violations)].join("\n")}\n`);
  const unused = [...ALLOWED.keys()].filter((k) => !used.has(k));
  assert.deepEqual(unused, [], `allowlist entries nothing needs any more:\n${unused.join("\n")}`);
});

test("the scan would catch the reads this test exists for", () => {
  assert.ok(referenced("tests/scripts/cooldown.test.mjs").has(".github/dependabot.yml"));
  assert.ok([...referenced("frontend/annotator/src/core/_fixture.ts")].some((p) => p.startsWith("tests/fixtures")));
  assert.ok([...referenced("tests/docs/test_doc_snippets.py")].some((p) => p.startsWith("docs/content")));
});

test("matrix commands, pnpm scripts, imports and conftest files are all followed", () => {
  const all = units();
  const filesOfJob = (job) => new Set(all.filter((u) => u.job === job).flatMap((u) => u.files));
  assert.ok(filesOfJob("e2e").size > 0, "the e2e matrix commands scan nothing");
  assert.ok(filesOfJob("annotator-e2e").size > 0, "pnpm e2e resolves to no spec files");
  assert.ok(filesOfJob("python").has("tests/conftest.py"), "conftest.py is not followed");
  assert.ok(filesOfJob("frontend-test").has("tests/scripts/ci_job_reads.test.mjs"), "pnpm test:scripts resolves to no script tests");
  assert.ok(
    [...filesOfJob("frontend-test")].some((f) => /^frontend\/ui-core\/.*\.test\.tsx?$/.test(f)),
    "the ui-core shards resolve to no test files",
  );
});
