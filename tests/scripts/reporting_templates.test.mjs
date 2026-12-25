// Run with: pnpm test:scripts  (also part of the root `pnpm test`)
//
// The issue forms and the pull-request template are projections of
// docs/content/reporting.md that GitHub renders. This holds them to the policy: each
// form is the one the policy names, asks for what the policy says a report contains, and
// points at the policy; security has a private route and no blank issue bypasses the forms.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const read = (file) => readFileSync(path.join(ROOT, file), "utf8");
const POLICY = read("docs/content/reporting.md");
const POLICY_URL = "https://github.com/Robomous/VisionSet/blob/main/docs/content/reporting.md";
const SECURITY_URL = "https://github.com/Robomous/VisionSet/security/policy";

const field = (form, id) => {
  const start = form.indexOf(`    id: ${id}\n`);
  assert.notEqual(start, -1, `no field ${id}`);
  const next = form.indexOf("\n  - type:", start);
  return form.slice(start, next === -1 ? undefined : next);
};

const FORMS = {
  ".github/ISSUE_TEMPLATE/bug_report.yml": {
    label: "bug",
    required: ["version", "environment", "reproduction", "expected", "actual", "impact"],
    optional: ["evidence", "hypotheses"],
  },
  ".github/ISSUE_TEMPLATE/workflow_gap.yml": {
    label: "enhancement",
    required: ["version", "workflow", "gap", "impact"],
    optional: ["environment", "proposal"],
  },
};

for (const [file, expected] of Object.entries(FORMS)) {
  test(`${file} is the form the policy names and asks what it asks`, () => {
    const form = read(file);
    const name = /^name: (.+)$/m.exec(form)[1];
    assert.ok(POLICY.includes(`*${name}*`), `the policy does not name the "${name}" form`);
    assert.match(form, new RegExp(`^labels: \\["${expected.label}"\\]$`, "m"));
    assert.ok(POLICY.includes(`\`${expected.label}\``), `the policy does not name the ${expected.label} label`);
    assert.ok(form.includes(POLICY_URL), "the form does not link the policy");
    assert.doesNotMatch(form, /^(assignees|projects|type):/m, "a reporter cannot be asked to triage");
    for (const id of expected.required) assert.match(field(form, id), /required: true/, `${id} must be required`);
    for (const id of expected.optional) assert.doesNotMatch(field(form, id), /required: true/, `${id} must be optional`);
    assert.match(field(form, "checks"), /searched open and closed issues/);
  });
}

test("blank issues are off and security reports have a private route", () => {
  const config = read(".github/ISSUE_TEMPLATE/config.yml");
  assert.match(config, /^blank_issues_enabled: false$/m);
  assert.ok(config.includes(SECURITY_URL));
  assert.ok(config.includes(POLICY_URL));
  assert.ok(read(".github/ISSUE_TEMPLATE/bug_report.yml").includes(SECURITY_URL));
});

test("the pull-request template carries the sections the policy lists", () => {
  const template = read(".github/pull_request_template.md");
  for (const heading of ["Scope", "Related issues", "Verification", "Accountability", "Documentation and contracts", "Release note", "Remaining limitations"]) {
    assert.match(template, new RegExp(`^## ${heading}$`, "m"));
  }
  assert.ok(template.includes(POLICY_URL));
  const anchor = "CONTRIBUTING.md#accountable-contributions-and-responsible-automation";
  assert.ok(template.includes(anchor), "the template does not link the accountability rules");
  assert.ok(POLICY.includes(anchor), "the policy does not link the accountability rules");
  assert.match(read("CONTRIBUTING.md"), /^## Accountable contributions and responsible automation$/m);
  assert.match(template, /`Closes #N` only when this pull request completes issue N/);
  assert.match(POLICY, /`Closes #N` only when the pull request completes issue `N`/);
});
