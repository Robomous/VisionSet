// Holds the SonarQube job in ci.yml to its security rules, and sonar-project.properties to
// the tree: a mistake in either shows up only in an analysis nobody compares with anything.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const ROOT = join(fileURLToPath(new URL("../..", import.meta.url)));
const read = (...parts) => readFileSync(join(ROOT, ...parts), "utf8");
const tracked = execFileSync("git", ["ls-files"], { cwd: ROOT, encoding: "utf8" }).split("\n").filter(Boolean);

const workflow = read(".github", "workflows", "ci.yml");
const jobs = new Map(
  workflow
    .slice(workflow.indexOf("\njobs:\n"))
    .split(/^(?=  [a-z0-9-]+:\n)/m)
    .map((text) => [/^ {2}([a-z0-9-]+):\n/.exec(text)?.[1], text]),
);
const sonar = jobs.get("sonar");
const coverage = jobs.get("coverage");

const properties = new Map(
  read("sonar-project.properties")
    .replace(/\\\n\s*/g, "")
    .split("\n")
    .filter((line) => line.trim() && !line.startsWith("#"))
    .map((line) => [line.slice(0, line.indexOf("=")).trim(), line.slice(line.indexOf("=") + 1).trim()]),
);
const list = (key) => properties.get(key).split(",").map((entry) => entry.trim());

/** SonarScanner's patterns: `**` crosses directories, `*` does not. */
const matcher = (pattern) =>
  new RegExp(
    `^${pattern
      .split(/(\*\*\/|\*\*|\*)/)
      .map((part) => ({ "**/": "(?:.*/)?", "**": ".*", "*": "[^/]*" })[part] ?? part.replace(/[.+()[\]{}$^|]/g, "\\$&"))
      .join("")}$`,
  );
const matchesAny = (patterns) => {
  const compiled = patterns.map(matcher);
  return (file) => compiled.some((re) => re.test(file));
};

test("only the analysis job can request an identity token", () => {
  const holders = [...jobs].filter(([, text]) => /^\s*id-token: write$/m.test(text)).map(([id]) => id);
  assert.deepEqual(holders, ["sonar"]);
  const writes = [...workflow.matchAll(/^\s*(permissions|[a-z-]+): (write|write-all)$/gm)].map((m) => m[1]);
  assert.deepEqual(writes, ["id-token"], "no job may hold any other write permission");
  assert.doesNotMatch(workflow.slice(0, workflow.indexOf("\njobs:\n")), /^\s+id-token:/m);
  assert.match(sonar, /^ {4}permissions:\n {6}contents: read\n {6}id-token: write\n {4}steps:$/m);
  assert.doesNotMatch(workflow, /^ {2}(pull_request_target|workflow_run):/m);
  assert.doesNotMatch(sonar, /secrets\./);
});

test("the analysis job skips forks and Dependabot, and waits for activation", () => {
  // Compared whole: one more `||` would undo every guard and still contain each of them.
  assert.equal(
    /^ {4}if: (.+)$/m.exec(sonar)[1],
    "${{ !cancelled() && needs.coverage.result == 'success' && needs.coverage.outputs.analyze == 'true'" +
      " && vars.SONARQUBE_ANALYSIS == 'enabled' && (github.event_name == 'push' ||" +
      " (github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name == github.repository" +
      " && github.event.pull_request.user.login != 'dependabot[bot]')) }}",
  );
});

test("the analysis job runs pinned actions and no repository code", () => {
  const uses = [...sonar.matchAll(/^\s*(?:- )?uses: (.+)$/gm)].map((m) => m[1]);
  assert.ok(uses.length > 0);
  for (const ref of uses) assert.match(ref, /^[\w./-]+@[0-9a-f]{40} # v\d/, `${ref} must be pinned to a commit`);
  assert.equal([...sonar.matchAll(/^\s*(?:- )?run:/gm)].length, 1, "one shell step, which reads the newest commit");
  assert.doesNotMatch(sonar, /\b(pnpm|npm|uv|uvx|python3?|node|bash) [^\n]*(scripts|install|run|sync)/);
});

test("the token reaches the scan step alone", () => {
  assert.match(sonar, /export-env: "false"/);
  assert.equal([...workflow.matchAll(/outputs\.sonar-token/g)].length, 1);
});

test("a failed or cancelled shard stops the reports, and missing reports stop the analysis", () => {
  const condition = /^ {4}if: (.+)$/m.exec(coverage)[1];
  assert.match(condition, /needs\.python\.result == 'success'/);
  assert.match(condition, /needs\['frontend-test'\]\.result == 'success'/);
  assert.match(sonar, /needs\.coverage\.result == 'success'/);
  assert.doesNotMatch(coverage + sonar, /continue-on-error|\|\| true/);
});

test("the reports are combined from every shard the matrices declare", () => {
  const python = [...jobs.get("python").matchAll(/^ {10}- shard: (\d+)$/gm)].map((m) => m[1]);
  const frontend = /^ {8}shard: \[(.+)\]$/m.exec(jobs.get("frontend-test"))[1].split(",").map((n) => n.trim());
  const combined = (pattern) => [...coverage.matchAll(pattern)].map((m) => m[1]);
  assert.deepEqual(combined(/coverage-python-\d+\/python-(\d+)\.coverage/g), python);
  assert.deepEqual(combined(/\/coverage-frontend-(\d+)"/g), frontend);
});

test("every shard measures coverage", () => {
  const vitest = [...jobs.get("frontend-test").matchAll(/pnpm .*@visionset\/ui-core'? test.*$/gm)].map((m) => m[0]);
  assert.equal(vitest.length, 3);
  for (const command of vitest) assert.match(command, / --coverage( |$)/);
  assert.match(jobs.get("python"), /uv run pytest -n auto --cov --cov-report= "\$@"/);
});

test("the scanner reads the reports the coverage job writes", () => {
  for (const key of ["sonar.python.coverage.reportPaths", "sonar.javascript.lcov.reportPaths"]) {
    assert.ok(coverage.includes(properties.get(key)), `nothing writes ${properties.get(key)}`);
  }
});

test("every tracked file is source or test, never both", () => {
  const tests = list("sonar.test.inclusions");
  const excluded = list("sonar.exclusions");
  assert.deepEqual(excluded.slice(0, tests.length), tests, "a test pattern missing here is indexed twice and fails the scan");
  const isTest = matchesAny(tests);
  const isExcluded = matchesAny(excluded);

  const looksLikeTest = /(\.(test|spec|bench)\.[a-z]+|(^|\/)test_[^/]+\.py|(^|\/)conftest\.py)$/;
  assert.deepEqual(tracked.filter((f) => looksLikeTest.test(f) && !isTest(f)), [], "test files analysed as source");

  const lost = tracked.filter((f) => /\.(py|tsx?|m?js|css|sh|astro)$/.test(f) && isExcluded(f) && !isTest(f));
  assert.deepEqual(
    lost.filter((f) => !f.startsWith("frontend/ui-core/src/generated/")),
    [],
    "first-party code left out of the analysis",
  );
});

test("every pattern still matches something", () => {
  for (const key of ["sonar.exclusions", "sonar.coverage.exclusions"]) {
    for (const pattern of list(key)) {
      if (pattern === "coverage-reports/**") continue;
      assert.ok(tracked.some(matchesAny([pattern])), `${key}: ${pattern} matches no tracked file`);
    }
  }
});

test("no measured file is excluded from coverage", () => {
  const isUnmeasured = matchesAny(list("sonar.coverage.exclusions"));
  const measured = tracked.filter((f) => /^(src\/visionset\/.*\.py|frontend\/[^/]+\/src\/.*\.tsx?)$/.test(f));
  assert.ok(measured.length > 0);
  assert.deepEqual(measured.filter(isUnmeasured), []);
});
