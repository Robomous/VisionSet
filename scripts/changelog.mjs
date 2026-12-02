// Release-note fragments in `changelog.d/`, assembled into CHANGELOG.md at release time.
// The policy is in changelog.d/README.md.
//
// Usage:
//   node scripts/changelog.mjs check [--base REF] [--title "PR title"]
//   node scripts/changelog.mjs preview [--date YYYY-MM-DD]
//   node scripts/changelog.mjs assemble --date YYYY-MM-DD
//   node scripts/changelog.mjs notes [--version X.Y.Z]
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { pep440ToNpm, readVersion } from "./sync_versions.mjs";

export const CATEGORIES = ["added", "changed", "deprecated", "removed", "fixed", "security"];
export const MAX_WORDS = 50;
export const MAX_WORDS_LONG = 100;
export const FRAGMENT_DIR = "changelog.d";
export const EXEMPT_TITLE = /^chore\((release|changelog)\)!?:/;

const REPO_URL = "https://github.com/Robomous/VisionSet";
const NOT_FRAGMENTS = new Set(["README.md"]);
const NAME = new RegExp(
  `^(?:(?<issue>[1-9][0-9]*)|\\+(?<slug>[a-z0-9][a-z0-9-]*))\\.(?<category>${CATEGORIES.join("|")})(?:\\.(?<counter>[1-9][0-9]*))?\\.md$`,
);
const LONG_ENTRY = /^<!--\s*long-entry:\s*(\S.*?)\s*-->\s*$/;
const PROTECTED = (file) => /^CHANGELOG(-[^/]+)?\.md$/.test(file);

class ChangelogError extends Error {}

const title = (category) => category[0].toUpperCase() + category.slice(1);

/** Parse a fragment's file name, or return null when it is not a valid one. */
export function parseName(name) {
  const match = NAME.exec(name);
  if (!match) return null;
  const { issue, slug, category, counter } = match.groups;
  return {
    name,
    issue: issue ? Number(issue) : null,
    slug: slug ?? null,
    category,
    counter: counter ? Number(counter) : 0,
  };
}

/** The rendered text of a fragment and the problems with it; an empty list means valid. */
export function parseBody(raw) {
  let lines = raw.replace(/\r\n/g, "\n").trim().split("\n");
  let limit = MAX_WORDS;
  const problems = [];
  if (LONG_ENTRY.test(lines[0])) {
    limit = MAX_WORDS_LONG;
    lines = lines.slice(1);
  } else if (lines[0].trimStart().startsWith("<!--")) {
    problems.push("a comment line must be `<!-- long-entry: <reason> -->` with a reason");
  }
  lines = lines.map((line) => line.trim());
  while (lines.length > 0 && lines[0] === "") lines.shift();
  const text = lines.join(" ").trim();
  const words = text === "" ? 0 : text.split(/\s+/).length;
  if (words === 0) problems.push("is empty");
  if (lines.includes("")) problems.push("must be one paragraph");
  if (lines.some((line) => /^#/.test(line))) problems.push("must not contain a heading");
  if (/^([-*+]|\d+\.)\s/.test(text)) problems.push("must not start with a list marker; the generator adds it");
  if (/\(#\d+\)\.?$/.test(text)) problems.push("must not end with an issue reference; the generator adds it");
  if (words > limit) {
    const hint = limit === MAX_WORDS ? " (see the long-entry exception in changelog.d/README.md)" : "";
    problems.push(`has ${words} words, over the limit of ${limit}${hint}`);
  }
  return { text, problems };
}

/** Every fragment in `changelog.d/`, sorted for rendering, and every problem found. */
export function readFragments(root) {
  const dir = path.join(root, FRAGMENT_DIR);
  const fragments = [];
  const problems = [];
  const names = existsSync(dir) ? readdirSync(dir).sort() : [];
  for (const name of names) {
    if (NOT_FRAGMENTS.has(name) || name.startsWith(".")) continue;
    const parsed = parseName(name);
    if (!parsed) {
      problems.push(
        `${FRAGMENT_DIR}/${name}: not a fragment name; expected <issue>.<category>[.<n>].md or ` +
          `+<slug>.<category>[.<n>].md with a category among ${CATEGORIES.join(", ")}`,
      );
      continue;
    }
    const body = parseBody(readFileSync(path.join(dir, name), "utf8"));
    for (const problem of body.problems) problems.push(`${FRAGMENT_DIR}/${name}: ${problem}`);
    fragments.push({ ...parsed, text: body.text });
  }
  fragments.sort(
    (a, b) =>
      (a.issue === null) - (b.issue === null) ||
      (a.issue ?? 0) - (b.issue ?? 0) ||
      (a.slug ?? "").localeCompare(b.slug ?? "") ||
      a.counter - b.counter,
  );
  return { fragments, problems };
}

export function renderEntry(fragment) {
  if (fragment.issue === null) return `- ${fragment.text}`;
  return `- ${fragment.text} ([#${fragment.issue}](${REPO_URL}/issues/${fragment.issue}))`;
}

/** The category blocks of a release section, in Keep a Changelog order. */
export function renderCategories(fragments) {
  const blocks = [];
  for (const category of CATEGORIES) {
    const entries = fragments.filter((f) => f.category === category);
    if (entries.length === 0) continue;
    blocks.push(`### ${title(category)}\n\n${entries.map(renderEntry).join("\n")}`);
  }
  return blocks.join("\n\n");
}

const escape = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const headingOf = (version) => new RegExp(`^## \\[${escape(version)}\\]`, "m");

/** The `## [Unreleased]` section's line range and its release summary. */
function unreleased(changelog) {
  const lines = changelog.split("\n");
  const start = lines.indexOf("## [Unreleased]");
  if (start === -1) throw new ChangelogError("CHANGELOG.md has no `## [Unreleased]` heading");
  let end = lines.findIndex((line, n) => n > start && line.startsWith("## "));
  if (end === -1) end = lines.length;
  return { lines, start, end, summary: lines.slice(start + 1, end).join("\n").trim() };
}

function checkDate(date) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date ?? "") || Number.isNaN(Date.parse(`${date}T00:00:00Z`))) {
    throw new ChangelogError(`--date must be an explicit YYYY-MM-DD release date, got ${date ?? "nothing"}`);
  }
  if (new Date(`${date}T00:00:00Z`).toISOString().slice(0, 10) !== date) {
    throw new ChangelogError(`--date ${date} is not a calendar date`);
  }
}

/** The section `assemble` would write, without writing anything. */
export function renderRelease(root, { version = readVersion(root), date = "unreleased" } = {}) {
  const { fragments, problems } = readFragments(root);
  if (problems.length > 0) throw new ChangelogError(`invalid fragments:\n  ${problems.join("\n  ")}`);
  const changelog = readFileSync(path.join(root, "CHANGELOG.md"), "utf8");
  const { summary } = unreleased(changelog);
  const parts = [`## [${version}] — ${date}`];
  if (summary) parts.push(summary);
  if (fragments.length > 0) parts.push(renderCategories(fragments));
  return { section: parts.join("\n\n"), fragments, changelog };
}

/** Write the release section into CHANGELOG.md and delete exactly the fragments it consumed. */
export function assemble(root, { date, version = readVersion(root) } = {}) {
  checkDate(date);
  const tag = `v${pep440ToNpm(version)}`;
  const { section, fragments, changelog } = renderRelease(root, { version, date });
  if (headingOf(version).test(changelog)) {
    throw new ChangelogError(`CHANGELOG.md already has a \`## [${version}]\` section; nothing was changed`);
  }
  if (fragments.length === 0) {
    throw new ChangelogError(`${FRAGMENT_DIR}/ holds no fragments; nothing was changed`);
  }
  const { lines, start, end } = unreleased(changelog);
  const out = [...lines.slice(0, start), "## [Unreleased]", "", section, "", ...lines.slice(end)];
  const compare = out.findIndex((line) => line.startsWith("[Unreleased]: "));
  if (compare === -1) throw new ChangelogError("CHANGELOG.md has no `[Unreleased]:` link reference");
  out.splice(compare, 1, `[Unreleased]: ${REPO_URL}/compare/${tag}...HEAD`, `[${version}]: ${REPO_URL}/releases/tag/${tag}`);
  writeFileSync(path.join(root, "CHANGELOG.md"), out.join("\n"));
  for (const fragment of fragments) unlinkSync(path.join(root, FRAGMENT_DIR, fragment.name));
  return fragments.map((f) => `${FRAGMENT_DIR}/${f.name}`);
}

/** The body of one assembled version section, for the GitHub Release notes. */
export function releaseNotes(root, { version = readVersion(root) } = {}) {
  const changelog = readFileSync(path.join(root, "CHANGELOG.md"), "utf8");
  const lines = changelog.split("\n");
  const start = lines.findIndex((line) => headingOf(version).test(line));
  if (start === -1) throw new ChangelogError(`CHANGELOG.md has no \`## [${version}]\` section; assemble it first`);
  let end = lines.findIndex((line, n) => n > start && line.startsWith("## "));
  if (end === -1) end = lines.length;
  const blob = `${REPO_URL}/blob/v${pep440ToNpm(version)}/`;
  return lines
    .slice(start + 1, end)
    .join("\n")
    .trim()
    .replace(/\]\((?![a-z][a-z0-9+.-]*:|#)([^)\s]+)\)/gi, (_, target) => `](${blob}${target})`);
}

/** Files a change touched, between the merge base with `base` (or `base` itself) and HEAD. */
export function changedFiles(root, base) {
  const git = (...args) => spawnSync("git", args, { cwd: root, encoding: "utf8" });
  const mergeBase = git("merge-base", base, "HEAD");
  const from = mergeBase.status === 0 ? mergeBase.stdout.trim() : base;
  const diff = git("diff", "--name-only", "--no-renames", from, "HEAD");
  if (diff.status !== 0) throw new ChangelogError(`git diff against ${base} failed: ${diff.stderr.trim()}`);
  return diff.stdout.split("\n").filter(Boolean);
}

/** Every problem with the fragments, and with a change that edits the changelog outside release preparation. */
export function check(root, { changed = null, prTitle = "" } = {}) {
  const { problems } = readFragments(root);
  if (changed !== null && !EXEMPT_TITLE.test(prTitle)) {
    for (const file of changed.filter(PROTECTED)) {
      problems.push(
        `${file}: only release preparation edits the changelog; add a fragment under ${FRAGMENT_DIR}/ instead ` +
          "(a release or changelog-maintenance pull request is titled `chore(release): ...` or `chore(changelog): ...`)",
      );
    }
  }
  return problems;
}

function option(args, name) {
  const at = args.indexOf(name);
  if (at === -1) return undefined;
  if (at + 1 >= args.length) throw new ChangelogError(`${name} needs a value`);
  return args[at + 1];
}

function main(argv) {
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
  const [command, ...args] = argv;
  const version = option(args, "--version");
  switch (command) {
    case "check": {
      const base = option(args, "--base");
      const changed = base === undefined ? null : changedFiles(root, base);
      const problems = check(root, { changed, prTitle: option(args, "--title") ?? "" });
      if (problems.length > 0) throw new ChangelogError(problems.join("\n"));
      console.log(`${readFragments(root).fragments.length} release-note fragment(s) are valid.`);
      return;
    }
    case "preview": {
      const date = option(args, "--date");
      if (date !== undefined) checkDate(date);
      const { section } = renderRelease(root, { version, date });
      console.log(section);
      return;
    }
    case "assemble": {
      const consumed = assemble(root, { date: option(args, "--date"), version });
      console.log(`Wrote CHANGELOG.md and removed ${consumed.length} fragment(s):\n  ${consumed.join("\n  ")}`);
      return;
    }
    case "notes":
      console.log(releaseNotes(root, { version }));
      return;
    default:
      throw new ChangelogError("usage: changelog.mjs check|preview|assemble|notes (see the header of this file)");
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  try {
    main(process.argv.slice(2));
  } catch (error) {
    if (!(error instanceof ChangelogError)) throw error;
    console.error(`changelog: ${error.message}`);
    process.exit(1);
  }
}
