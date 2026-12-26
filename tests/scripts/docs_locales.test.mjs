/** Every authored English documentation page has a same-path Spanish counterpart. */

import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { test } from "node:test";

const REPO = new URL("../..", import.meta.url);

function tracked(pattern) {
  const result = spawnSync("git", ["-C", REPO.pathname, "ls-files", pattern], { encoding: "utf8" });
  assert.equal(result.status, 0, "git ls-files must succeed");
  return new Set(result.stdout.split("\n").filter(Boolean));
}

test("every English documentation page has a neutral Latin American Spanish counterpart", () => {
  const english = [...tracked("docs/content/*.md"), ...tracked("docs/content/**/*.md")]
    .map((file) => file.replace(/^docs\/content\//, ""));
  const spanish = tracked("docs/content-es/*.md");
  const missing = english
    .filter((relative) => !spanish.has(`docs/content-es/${relative}`))
    .map((relative) => `docs/content-es/${relative}`);

  assert.deepEqual(missing, [], `missing Spanish documentation pages:\n  ${missing.join("\n  ")}`);
});
