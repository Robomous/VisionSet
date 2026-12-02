// Run with: pnpm test:scripts  (also part of the root `pnpm test`)
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import {
  assemble,
  changedFiles,
  check,
  parseBody,
  parseName,
  readFragments,
  releaseNotes,
  renderRelease,
} from "../../scripts/changelog.mjs";

const REPO = fileURLToPath(new URL("../../", import.meta.url));
const SCRIPT = path.join(REPO, "scripts", "changelog.mjs");

const CHANGELOG = `# Changelog

Preamble.

## [Unreleased]

The first stable release. See the [support matrix](docs/content/support-matrix.md).

## [0.0.1b6] — 2026-12-01

### Added

- Something published.

## Earlier releases

See the archive.

[Unreleased]: https://github.com/Robomous/VisionSet/compare/v0.0.1-beta.6...HEAD
[0.0.1b6]: https://github.com/Robomous/VisionSet/releases/tag/v0.0.1-beta.6
`;

function workspace(fragments = {}, { version = "0.1.0", changelog = CHANGELOG } = {}) {
  const root = mkdtempSync(path.join(os.tmpdir(), "changelog-"));
  writeFileSync(path.join(root, "VERSION"), `${version}\n`);
  writeFileSync(path.join(root, "CHANGELOG.md"), changelog);
  mkdirSync(path.join(root, "changelog.d"));
  writeFileSync(path.join(root, "changelog.d", "README.md"), "# Fragments\n");
  for (const [name, text] of Object.entries(fragments)) writeFileSync(path.join(root, "changelog.d", name), text);
  return root;
}

function snapshot(root) {
  const files = {};
  const walk = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (entry.name !== ".git") walk(full);
      } else files[path.relative(root, full)] = readFileSync(full, "utf8");
    }
  };
  walk(root);
  return files;
}

const words = (n) => Array.from({ length: n }, (_, i) => `w${i}`).join(" ");

test("the fragment name grammar accepts issues, suffixes and orphans, and nothing else", () => {
  assert.deepEqual(parseName("1453.fixed.md"), { name: "1453.fixed.md", issue: 1453, slug: null, category: "fixed", counter: 0 });
  assert.equal(parseName("1453.fixed.1.md").counter, 1);
  assert.equal(parseName("+cli-format-list.changed.md").slug, "cli-format-list");
  for (const category of ["added", "changed", "deprecated", "removed", "fixed", "security"]) {
    assert.ok(parseName(`7.${category}.md`), category);
  }
  for (const bad of [
    "1453.feature.md",
    "1453.Fixed.md",
    "0.fixed.md",
    "01.fixed.md",
    "1453.fixed.0.md",
    "1453.md",
    "fixed.md",
    "1453.fixed.txt",
    "+Upper.fixed.md",
    "+.fixed.md",
    "notes.md",
  ]) {
    assert.equal(parseName(bad), null, bad);
  }
});

test("a fragment is one short paragraph, with a reviewed long-entry exception", () => {
  assert.deepEqual(parseBody("Plain text,\nwrapped over lines.\n"), { text: "Plain text, wrapped over lines.", problems: [] });
  assert.match(parseBody("  \n").problems.join(), /is empty/);
  assert.match(parseBody("One.\n\nTwo.").problems.join(), /one paragraph/);
  assert.match(parseBody("# Title\nText.").problems.join(), /heading/);
  assert.match(parseBody("- A bullet.").problems.join(), /list marker/);
  assert.match(parseBody("Fixed a thing (#12).").problems.join(), /issue reference/);
  assert.deepEqual(parseBody(words(50)).problems, []);
  assert.match(parseBody(words(51)).problems.join(), /51 words, over the limit of 50/);

  const long = parseBody(`<!-- long-entry: breaking change needs the migration step -->\n${words(90)}`);
  assert.deepEqual(long.problems, []);
  assert.equal(long.text, words(90), "the marker is not rendered");
  assert.match(parseBody(`<!-- long-entry: reason -->\n${words(101)}`).problems.join(), /over the limit of 100/);
  assert.match(parseBody(`<!-- long-entry: -->\n${words(60)}`).problems.join(), /long-entry: <reason>/);
});

test("entries sort by issue number, then counter, with no-issue entries last", () => {
  const root = workspace({ "+b.fixed.md": "B.", "1453.fixed.1.md": "C.", "+a.fixed.md": "A.", "1453.fixed.md": "D.", "9.fixed.md": "E." });
  assert.deepEqual(
    readFragments(root).fragments.map((f) => f.name),
    ["9.fixed.md", "1453.fixed.md", "1453.fixed.1.md", "+a.fixed.md", "+b.fixed.md"],
  );
});

test("invalid names and bodies are reported by file", () => {
  const root = workspace({ "1.feature.md": "Text.", "2.fixed.md": "", "3.fixed.md": "Fine." });
  assert.deepEqual(
    check(root).map((p) => p.split(":")[0]),
    ["changelog.d/1.feature.md", "changelog.d/2.fixed.md"],
  );
});

test("preview renders categories in order with issue links and changes nothing", () => {
  const root = workspace({
    "1453.fixed.1.md": "Second fix for the same issue.",
    "1453.fixed.md": "First fix.",
    "+orphan.fixed.md": "A fix with no issue.",
    "20.added.md": "A feature.",
    "9.security.md": "A security fix.",
  });
  const before = snapshot(root);
  const { section } = renderRelease(root);
  assert.equal(
    section,
    [
      "## [0.1.0] — unreleased",
      "",
      "The first stable release. See the [support matrix](docs/content/support-matrix.md).",
      "",
      "### Added",
      "",
      "- A feature. ([#20](https://github.com/Robomous/VisionSet/issues/20))",
      "",
      "### Fixed",
      "",
      "- First fix. ([#1453](https://github.com/Robomous/VisionSet/issues/1453))",
      "- Second fix for the same issue. ([#1453](https://github.com/Robomous/VisionSet/issues/1453))",
      "- A fix with no issue.",
      "",
      "### Security",
      "",
      "- A security fix. ([#9](https://github.com/Robomous/VisionSet/issues/9))",
    ].join("\n"),
  );
  assert.deepEqual(snapshot(root), before, "preview wrote nothing");
});

test("assembly writes the dated VERSION section, moves the summary and consumes only its fragments", () => {
  const root = workspace({ "1453.fixed.md": "First fix.", "1453.fixed.1.md": "Second fix.", "+orphan.added.md": "Added." });
  const consumed = assemble(root, { date: "2026-12-05" });
  assert.deepEqual(consumed.sort(), ["changelog.d/+orphan.added.md", "changelog.d/1453.fixed.1.md", "changelog.d/1453.fixed.md"]);
  assert.deepEqual(readdirSync(path.join(root, "changelog.d")), ["README.md"]);

  const changelog = readFileSync(path.join(root, "CHANGELOG.md"), "utf8");
  assert.match(changelog, /## \[Unreleased\]\n\n## \[0\.1\.0\] — 2026-12-05\n\nThe first stable release\./);
  assert.match(changelog, /### Added\n\n- Added\.\n\n### Fixed\n\n- First fix\. .*\n- Second fix\. .*\n\n## \[0\.0\.1b6\] — 2026-12-01/);
  assert.match(changelog, /\[Unreleased\]: https:\/\/github\.com\/Robomous\/VisionSet\/compare\/v0\.1\.0\.\.\.HEAD\n\[0\.1\.0\]: https:\/\/github\.com\/Robomous\/VisionSet\/releases\/tag\/v0\.1\.0\n\[0\.0\.1b6\]/);
  assert.ok(changelog.includes("- Something published."), "published history is kept");
  assert.equal(changelog.match(/## \[0\.1\.0\]/g).length, 1);
});

test("a repeated assembly is refused and neither duplicates the release nor drops a later fragment", () => {
  const root = workspace({ "1.fixed.md": "A fix." });
  assemble(root, { date: "2026-12-05" });
  writeFileSync(path.join(root, "changelog.d", "2.fixed.md"), "A later fix.");
  const before = snapshot(root);
  assert.throws(() => assemble(root, { date: "2026-12-05" }), /already has a `## \[0\.1\.0\]` section/);
  assert.deepEqual(snapshot(root), before);
});

test("assembly refuses a missing or bad date, an invalid fragment, or nothing to release, and writes nothing", () => {
  const cases = [
    [{ "1.fixed.md": "A fix." }, undefined, /explicit YYYY-MM-DD/],
    [{ "1.fixed.md": "A fix." }, "2026-02-30", /not a calendar date/],
    [{ "1.fixed.md": "A fix.", "2.bogus.md": "Text." }, "2026-12-05", /invalid fragments/],
    [{}, "2026-12-05", /holds no fragments/],
  ];
  for (const [fragments, date, message] of cases) {
    const root = workspace(fragments);
    const before = snapshot(root);
    assert.throws(() => assemble(root, { date }), message);
    assert.deepEqual(snapshot(root), before);
  }
});

test("release notes are the assembled section with absolute links", () => {
  const root = workspace({ "1.fixed.md": "A fix." });
  assert.throws(() => releaseNotes(root), /assemble it first/);
  assemble(root, { date: "2026-12-05" });
  const notes = releaseNotes(root);
  assert.ok(notes.startsWith("The first stable release. See the [support matrix](https://github.com/Robomous/VisionSet/blob/v0.1.0/docs/content/support-matrix.md)."));
  assert.ok(notes.endsWith("- A fix. ([#1](https://github.com/Robomous/VisionSet/issues/1))"));
  assert.equal(releaseNotes(root, { version: "0.0.1b6" }), "### Added\n\n- Something published.");
});

test("an ordinary change may not edit the changelog; a release or changelog-maintenance change may", () => {
  const root = workspace();
  for (const file of ["CHANGELOG.md", "CHANGELOG-0.0.1b5-and-earlier.md"]) {
    assert.match(check(root, { changed: [file], prTitle: "fix: something (#1)" }).join(), /only release preparation/);
    assert.deepEqual(check(root, { changed: [file], prTitle: "chore(release): 0.1.0" }), []);
    assert.deepEqual(check(root, { changed: [file], prTitle: "chore(changelog): adopt fragments" }), []);
  }
  assert.deepEqual(check(root, { changed: ["changelog.d/1.fixed.md", "docs/CHANGELOG.md"], prTitle: "fix: x" }), []);
});

test("two branches adding fragments for the same issue and category merge without conflict", () => {
  const root = workspace();
  const git = (...args) => {
    const run = spawnSync("git", ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", ...args], {
      cwd: root,
      encoding: "utf8",
    });
    assert.equal(run.status, 0, `git ${args.join(" ")}: ${run.stderr}`);
  };
  const branch = (name, file, text) => {
    git("checkout", "-q", "-b", name, "main");
    writeFileSync(path.join(root, file), text);
    git("add", ".");
    git("commit", "-qm", name);
  };
  git("init", "-q", "-b", "main");
  git("add", ".");
  git("commit", "-qm", "base");
  branch("a", "changelog.d/1453.fixed.md", "One fix.");
  branch("b", "changelog.d/1453.fixed.1.md", "Another fix.");
  branch("edits-changelog", "CHANGELOG.md", `${CHANGELOG}\nedited\n`);

  assert.deepEqual(changedFiles(root, "main"), ["CHANGELOG.md"]);
  assert.match(check(root, { changed: changedFiles(root, "main"), prTitle: "fix: c" }).join(), /CHANGELOG\.md: only release/);

  git("checkout", "-q", "main");
  git("merge", "-q", "--no-ff", "-m", "merge a", "a");
  git("merge", "-q", "--no-ff", "-m", "merge b", "b");
  assert.deepEqual(readFragments(root).fragments.map((f) => f.name), ["1453.fixed.md", "1453.fixed.1.md"]);
  rmSync(root, { recursive: true, force: true });
});

test("the committed fragments are valid, and the preview command reads them without writing", () => {
  assert.deepEqual(check(REPO), []);
  assert.ok(existsSync(path.join(REPO, "changelog.d", "README.md")));
  const read = () => [readFileSync(path.join(REPO, "CHANGELOG.md"), "utf8"), readdirSync(path.join(REPO, "changelog.d")).sort()];
  const before = read();
  const run = spawnSync(process.execPath, [SCRIPT, "preview"], { encoding: "utf8" });
  assert.equal(run.status, 0, run.stderr);
  assert.match(run.stdout, /^## \[.+\] — unreleased\n/);
  assert.deepEqual(read(), before);
});
