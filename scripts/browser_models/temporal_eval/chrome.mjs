import { createRequire } from "node:module";
import path from "node:path";
import { pathToFileURL } from "node:url";

/** Playwright from the scratch install: it is not a dependency of this repository. */
export const loadChromium = async (scratch) => {
  try {
    const resolved = createRequire(path.join(scratch, "package.json")).resolve("playwright");
    const loaded = await import(pathToFileURL(resolved).href);
    return (loaded.default ?? loaded).chromium;
  } catch {
    throw new Error(`playwright is not installed in ${scratch}/node_modules`);
  }
};

/** Headed for WebGPU: headless Chromium exposes no adapter on the machine measured. */
export const launchChrome = (chromium, { headless = false } = {}) =>
  chromium.launch({
    channel: "chrome",
    headless,
    args: [
      "--enable-unsafe-webgpu",
      "--enable-features=Vulkan,WebGPU",
      "--use-angle=vulkan",
      "--ignore-gpu-blocklist",
    ],
  });
