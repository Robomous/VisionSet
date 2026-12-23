#!/usr/bin/env node
/** Times the package's built sequence worker on a long clip, and records what the browser holds. */
import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { access, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs, promisify } from "node:util";
import { launchChrome, loadChromium } from "../temporal_eval/chrome.mjs";
import { startServer } from "../temporal_eval/server.mjs";
import { GRAPH_FILES, configOf, parseGpuMemory, parseStatus, tableOf } from "./bench_lib.mjs";

const run = promisify(execFile);
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, "../../..");
const dist = path.join(root, "frontend/browser-inference/dist");
const SAMPLE_MS = 500;

const optionsOf = () => {
  const text = { type: "string" };
  const { values } = parseArgs({
    options: {
      scratch: text,
      graphs: {
        ...text,
        default: path.join(root, "frontend/browser-inference/model-artifacts/sam2.1-hiera-tiny"),
      },
      provider: text,
      frames: text,
      objects: text,
      width: text,
      height: text,
      out: text,
      "max-memory-bytes": text,
    },
  });
  return { values, config: configOf(values) };
};

const requireFile = async (file, how) => {
  await access(file).catch(() => {
    throw new Error(`${file} is missing: ${how}`);
  });
};

/** Follows Chrome's own processes: what each held before the graphs loaded, and its peak since. */
const watchProcesses = async (browser) => {
  const cdp = await browser.newBrowserCDPSession();
  const { processInfo } = await cdp.send("SystemInfo.getProcessInfo");
  await cdp.detach();
  const watched = processInfo
    .map(({ type, id }) => ({ type: type.toLowerCase(), pid: id, baseline: null, peak: null }))
    .filter(({ type }) => type === "renderer" || type === "gpu");
  const gpuPid = watched.find(({ type }) => type === "gpu")?.pid;
  const gpu = { baseline: null, peak: null };
  let gpuReason = gpuPid === undefined ? "Chrome reported no GPU process" : null;

  const sample = async (key) => {
    const highest = (old, value) => (value === null ? old : Math.max(old ?? 0, value));
    for (const one of watched) {
      const text = await readFile(`/proc/${one.pid}/status`, "utf8").catch(() => "");
      const { rss, peak } = parseStatus(text);
      if (key === "baseline") one.baseline = rss;
      one.peak = highest(one.peak, peak);
    }
    if (gpuReason !== null) return;
    try {
      const { stdout } = await run("nvidia-smi", ["-q", "-x"], { maxBuffer: 2 ** 26 });
      const used = parseGpuMemory(stdout, gpuPid);
      if (key === "baseline") gpu.baseline = used;
      gpu.peak = highest(gpu.peak, used);
    } catch (error) {
      gpuReason = `nvidia-smi could not be read: ${error.code ?? error.message}`;
    }
  };

  await sample("baseline");
  let stopped = false;
  const loop = (async () => {
    while (!stopped) {
      await new Promise((resolve) => setTimeout(resolve, SAMPLE_MS));
      await sample("peak");
    }
  })();

  return async () => {
    stopped = true;
    await loop;
    const heaviest = (type) => {
      const found = watched.filter((one) => one.type === type).sort((a, b) => b.peak - a.peak)[0];
      if (found === undefined || found.peak === null) {
        const reason = found ? "/proc could not be read" : `Chrome reported no ${type} process`;
        return { baseline: null, peak: null, reason };
      }
      return { pid: found.pid, baseline: found.baseline, peak: found.peak };
    };
    const unlisted = "nvidia-smi listed no memory for Chrome's GPU process";
    return {
      processes: { renderer: heaviest("renderer"), gpu: heaviest("gpu") },
      gpuMemory: {
        ...gpu,
        ...(gpu.peak === null && { reason: gpuReason ?? unlisted }),
        ...(gpu.peak !== null && gpu.baseline === null && { baselineReason: `${unlisted} before load` }),
      },
    };
  };
};

const buildOf = async () => {
  const git = async (...args) => (await run("git", ["-C", root, ...args])).stdout.trim();
  const worker = await readFile(path.join(dist, "browser/worker.js"));
  return {
    commit: await git("rev-parse", "HEAD"),
    uncommittedChanges: (await git("status", "--porcelain")) !== "",
    workerSha256: createHash("sha256").update(worker).digest("hex"),
  };
};

const main = async () => {
  const { values, config } = optionsOf();
  await requireFile(
    path.join(dist, "browser/worker.js"),
    "run pnpm --filter @visionset/browser-inference build",
  );
  for (const name of Object.values(GRAPH_FILES)) {
    await requireFile(path.join(values.graphs, `${name}.onnx`), "run export.py");
  }
  const chromium = await loadChromium(values.scratch);
  const server = await startServer({
    mounts: { ort: path.join(dist, "browser/ort"), graphs: values.graphs, ref: dist },
    pages: {
      "/": path.join(here, "../temporal_eval/page.html"),
      "/page.mjs": path.join(here, "bench_page.mjs"),
      "/bench_lib.mjs": path.join(here, "bench_lib.mjs"),
    },
  });
  let browser;
  try {
    browser = await launchChrome(chromium, { headless: config.provider === "wasm" });
    const page = await browser.newPage();
    const died = new Promise((_, reject) => {
      page.on("crash", () => reject(new Error("the page crashed")));
      page.on("close", () => reject(new Error("the page was closed")));
    });
    died.catch(() => {});
    page.on("pageerror", (error) => console.error(`page error: ${error.message}`));
    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    await page.waitForFunction(() => window.harnessReady === true, null, { timeout: 60000 });

    const stop = await watchProcesses(browser);
    let answered;
    let memory;
    try {
      answered = await Promise.race([page.evaluate((given) => window.runBench(given), config), died]);
    } finally {
      memory = await stop();
    }
    const { environment, ...result } = answered;
    const report = {
      config,
      environment: { browser: browser.version(), ...environment, ...(await buildOf()) },
      result,
      ...memory,
    };
    if (values.out) await writeFile(values.out, `${JSON.stringify(report, null, 2)}\n`);
    console.log(tableOf(report));
    if (result.error !== null) {
      const { code, message, cause } = result.error;
      console.error(`FAILED ${code ?? "without a code"}: ${message}${cause ? ` (${cause})` : ""}`);
      process.exitCode = 1;
    }
  } finally {
    await browser?.close();
    server.close();
  }
};

await main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
