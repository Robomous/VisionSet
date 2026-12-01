// Run with: pnpm test:scripts
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { resolveDistTag } from "../../scripts/npm_dist_tag.mjs";

const ROOT = path.join(fileURLToPath(new URL("../..", import.meta.url)));
const read = (file) => readFileSync(path.join(ROOT, file), "utf8");
const publishNpm = read(".github/workflows/publish-npm.yml");
const publishPypi = read(".github/workflows/publish-pypi.yml");
const verifyNpm = read("scripts/verify_npm_packages.sh");

const manifests = readdirSync(path.join(ROOT, "frontend"), { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => JSON.parse(read(`frontend/${entry.name}/package.json`)));
const publishable = manifests.filter((m) => !m.private).map((m) => m.name).sort();
const filtered = (text, verb) =>
  [...text.matchAll(new RegExp(`--filter (@visionset/[a-z-]+)\\s+${verb}\\b`, "g"))].map((m) => m[1]);
const published = filtered(publishNpm, "publish");

test("the npm workflow publishes exactly the frontend packages that are not private", () => {
  assert.deepEqual([...published].sort(), publishable);
  assert.deepEqual([...new Set(filtered(publishNpm, "pack"))].sort(), publishable);
});

test("browser-inference is an internal component, not an npm package", () => {
  const manifest = manifests.find((m) => m.name === "@visionset/browser-inference");
  assert.equal(manifest.private, true);
  assert.ok(!published.includes(manifest.name));
});

test("every published package is published after the workspace packages it depends on", () => {
  for (const [index, name] of published.entries()) {
    const deps = manifests.find((m) => m.name === name).dependencies ?? {};
    for (const [dep, range] of Object.entries(deps)) {
      if (!range.startsWith("workspace:")) continue;
      assert.ok(published.indexOf(dep) !== -1 && published.indexOf(dep) < index, `${dep} must precede ${name}`);
    }
  }
});

test("the tarball verification packs every published package", () => {
  const packed = new Set(filtered(verifyNpm, "pack"));
  for (const name of publishable) assert.ok(packed.has(name), `${name} is published but never verified`);
});

test("every action in the publish workflows is pinned to a commit", () => {
  for (const workflow of [publishNpm, publishPypi]) {
    const uses = [...workflow.matchAll(/^\s*(?:- )?uses: (\S+)/gm)].map((m) => m[1]);
    assert.ok(uses.length > 0);
    for (const ref of uses) assert.match(ref, /@[0-9a-f]{40}$/, `${ref} must be pinned to a full commit SHA`);
  }
});

test("the PyPI workflow uploads the Gemini archive it built, with its checksums", () => {
  const outDir = /build_archive\.py --out-dir "\$RUNNER_TEMP\/(\w+)"/.exec(publishPypi)?.[1];
  assert.ok(outDir);
  assert.match(publishPypi, new RegExp(`cd "\\$RUNNER_TEMP/${outDir}" && sha256sum -- \\*\\.tar\\.gz > SHA256SUMS`));
  assert.match(publishPypi, new RegExp(`path: \\$\\{\\{ runner\\.temp \\}\\}/${outDir}/\\n\\s+if-no-files-found: error`));
  assert.ok(publishPypi.indexOf("upload-artifact") < publishPypi.indexOf("name: Publish\n"));
});

test("the npm workflow publishes under the resolved dist-tag, not the raw input", () => {
  assert.match(publishNpm, /default: auto/);
  const tags = [...publishNpm.matchAll(/DIST_TAG: (.+)/g)].map((m) => m[1]);
  assert.equal(tags.length, published.length);
  for (const tag of tags) assert.equal(tag, "${{ steps.dist-tag.outputs.tag }}");
});

test("auto puts a stable version on latest", () => {
  assert.equal(resolveDistTag({ version: "0.1.0", requested: "auto", published: [] }), "latest");
  assert.equal(resolveDistTag({ version: "0.2.0", requested: "auto", published: ["0.1.0"] }), "latest");
});

test("auto keeps a prerelease on latest only while nothing stable is published", () => {
  const betas = ["0.0.1-beta.4", "0.0.1-beta.5"];
  assert.equal(resolveDistTag({ version: "0.0.1-beta.6", requested: "auto", published: betas }), "latest");
  assert.equal(resolveDistTag({ version: "0.1.1-rc.1", requested: "auto", published: [...betas, "0.1.0"] }), "beta");
});

test("latest is refused for a prerelease once a stable version is published", () => {
  assert.throws(
    () => resolveDistTag({ version: "0.1.1-rc.1", requested: "latest", published: ["0.1.0"] }),
    /refusing to put prerelease/,
  );
  assert.equal(resolveDistTag({ version: "0.1.1-rc.1", requested: "next", published: ["0.1.0"] }), "next");
});

test("a requested tag must be a tag name", () => {
  for (const bad of ["", "Latest", "1.0.0", "beta tag", "$(id)"]) {
    assert.throws(() => resolveDistTag({ version: "0.1.0", requested: bad, published: [] }), /not a dist-tag name/);
  }
});
