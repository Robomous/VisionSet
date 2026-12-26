/** Every authored English documentation page has a same-path Spanish counterpart. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { trackedFiles } from "./tracked.mjs";

const REPO = new URL("../../", import.meta.url);

function pages(corpus) {
  return trackedFiles([`${corpus}/*.md`]).map((file) => file.slice(corpus.length + 1)).sort();
}

test("English and Spanish documentation have the same relative page paths", () => {
  assert.deepEqual(pages("docs/content-es"), pages("docs/content"));
});

test("Spanish pages contain no leftover translation placeholders", () => {
  for (const page of pages("docs/content-es")) {
    const file = `docs/content-es/${page}`;
    assert.doesNotMatch(readFileSync(new URL(file, REPO), "utf8"), /VSPACEHOLDER\d+END/, file);
  }
});
