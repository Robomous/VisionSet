import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const ROOT = join(fileURLToPath(new URL("../..", import.meta.url)));
const workflow = readFileSync(join(ROOT, ".github", "workflows", "security-scans.yml"), "utf8");

test("every action in the security scans is pinned to a commit", () => {
  const uses = [...workflow.matchAll(/^\s*(?:- )?uses: (\S+)/gm)].map((m) => m[1]);
  assert.ok(uses.length > 0);
  for (const ref of uses) {
    assert.match(ref, /@[0-9a-f]{40}$/, `${ref} must be pinned to a full commit SHA`);
  }
  for (const line of workflow.split("\n").filter((l) => /uses: /.test(l))) {
    assert.match(line, /# v\d/, `${line.trim()} must carry its version as a comment`);
  }
});

test("the downloaded tools are pinned to exact versions", () => {
  assert.match(workflow, /^ {2}PIP_AUDIT_VERSION: "\d+\.\d+\.\d+"$/m);
  assert.match(workflow, /^ {2}CYCLONEDX_PY_VERSION: "\d+\.\d+\.\d+"$/m);
  assert.match(workflow, /^ {2}GITLEAKS_VERSION: "\d+\.\d+\.\d+"$/m);
  assert.match(workflow, /^ {2}GITLEAKS_SHA256: "[0-9a-f]{64}"$/m);
  assert.match(workflow, /pip-audit==\$PIP_AUDIT_VERSION/);
  assert.match(workflow, /cyclonedx-bom==\$CYCLONEDX_PY_VERSION/);
  assert.doesNotMatch(workflow, /releases\/latest|gitleaks-action/);
});

test("the gitleaks tarball is verified before it is unpacked", () => {
  const check = workflow.indexOf("sha256sum --check --strict");
  const unpack = workflow.indexOf("tar -xzf");
  assert.ok(check !== -1 && unpack !== -1 && check < unpack);
});

test("uv and Node come from the repository's own pins", () => {
  assert.match(workflow, /^ {10}version: "0\.12\.3"$/m);
  assert.match(workflow, /node-version-file: \.nvmrc/);
});

test("write access is held by the release upload job alone", () => {
  assert.match(workflow, /^permissions:\n {2}contents: read$/m);
  const writes = [...workflow.matchAll(/contents: write/g)];
  assert.equal(writes.length, 1);
  const job = workflow.slice(workflow.indexOf("  attach-sbom:"));
  assert.match(job, /contents: write/);
  assert.match(job, /if: github\.event_name == 'release'/);
});

test("each scan runs against the exceptions file", () => {
  for (const scope of ["pip-audit", "pnpm-audit", "secret"]) {
    assert.match(workflow, new RegExp(`security_exceptions ignore ${scope}`));
  }
  assert.match(workflow, /security_exceptions check/);
  assert.match(workflow, /fetch-depth: 0/);
});

test("no scan step is allowed to fail quietly", () => {
  const code = workflow
    .split("\n")
    .filter((line) => !line.trimStart().startsWith("#"))
    .join("\n");
  assert.doesNotMatch(code, /continue-on-error/);
  assert.doesNotMatch(code, /\|\|\s*true/);
  assert.doesNotMatch(code, /--ignore-registry-errors/);
});

test("a secret can be excused only in the exceptions file", () => {
  assert.match(workflow, /--ignore-gitleaks-allow/);
  assert.match(workflow, /--config security\/gitleaks\.toml/);
  assert.match(workflow, /-name \.gitleaksignore -o -name \.gitleaks\.toml/);
  const stray = workflow.indexOf("-name .gitleaksignore");
  assert.ok(stray < workflow.indexOf('gitleaks" git'), "the stray-file check runs first");

  const config = readFileSync(join(ROOT, "security", "gitleaks.toml"), "utf8")
    .split("\n")
    .filter((line) => line.trim() !== "" && !line.trimStart().startsWith("#"));
  assert.deepEqual(config, ["[extend]", "useDefault = true"]);
});

test("the cool-down cut-off comes from scripts/cooldown.sh, not a number of days", () => {
  assert.doesNotMatch(workflow, /days ago|\d+ days/);
  const cutoffs = [...workflow.matchAll(/--exclude-newer "\$cutoff"/g)];
  const sources = [...workflow.matchAll(/cutoff=\$\(bash scripts\/cooldown\.sh --cutoff\)/g)];
  assert.equal(cutoffs.length, 2);
  assert.equal(sources.length, 2);
});

test("pnpm audit runs once over the whole workspace", () => {
  const audits = [...workflow.matchAll(/^\s*pnpm .*\baudit\b.*$/gm)].map((m) => m[0].trim());
  assert.equal(audits.length, 1);
  assert.doesNotMatch(audits[0], /--filter/);
  assert.match(audits[0], /--prod/);
});

test("every workspace package is in the SBOM and the licence audit", () => {
  const packages = readdirSync(join(ROOT, "frontend"), { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name)
    .sort();
  assert.match(workflow, new RegExp(`for package in ${packages.join(" ")}; do\\n[^\\n]*sbom`));
  const audit = readFileSync(join(ROOT, "scripts", "licence_audit.py"), "utf8");
  for (const name of packages) assert.match(audit, new RegExp(`"${name}"`));
});

test("the pip-audit run is held to the report check", () => {
  assert.match(workflow, /scan_reports unmark/);
  assert.match(workflow, /scan_reports pip-audit-report/);
  assert.match(workflow, /scan_reports sbom --allow-empty visionset-annotator\.cdx\.json/);
});
