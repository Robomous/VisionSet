#!/usr/bin/env node
/** Runs `quality_page.mjs` in Chrome for `quality.py`, which writes `--data` and reads `--out`. */
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { launchChrome, loadChromium } from "../temporal_eval/chrome.mjs";
import { startServer } from "../temporal_eval/server.mjs";

const { values } = parseArgs({
  options: {
    scratch: { type: "string" },
    graphs: { type: "string" },
    data: { type: "string" },
    out: { type: "string" },
    provider: { type: "string" },
    runs: { type: "string" },
    threads: { type: "string" },
  },
});

const here = path.dirname(fileURLToPath(import.meta.url));
const chromium = await loadChromium(values.scratch);
const server = await startServer({
  mounts: {
    ort: path.join(values.scratch, "node_modules", "onnxruntime-web", "dist"),
    graphs: values.graphs,
    ref: values.data,
  },
  dumpDir: values.out,
  pages: {
    "/": path.join(here, "../temporal_eval/page.html"),
    "/page.mjs": path.join(here, "quality_page.mjs"),
    "/host_loop.mjs": path.join(here, "host_loop.mjs"),
  },
});

let reported = false;
const went = (how) => () => reported || console.error(how);
const browser = await launchChrome(chromium, { headless: values.provider === "wasm" });
browser.on("disconnected", went("the browser exited"));
try {
  const page = await browser.newPage();
  page.on("crash", went("the page crashed"));
  page.on("close", went("the page was closed"));
  page.on("pageerror", (error) => console.error(`page error: ${error.message}`));
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.waitForFunction(() => window.harnessReady === true, null, { timeout: 60000 });
  const report = await page.evaluate((config) => window.runQuality(config), {
    ...JSON.parse(await readFile(path.join(values.data, "clip.json"), "utf8")),
    provider: values.provider,
    runs: Number(values.runs),
    threads: values.threads ? Number(values.threads) : undefined,
  });
  await writeFile(path.join(values.out, "page.json"), JSON.stringify(report));
  reported = true;
} finally {
  await browser.close();
  server.close();
}
