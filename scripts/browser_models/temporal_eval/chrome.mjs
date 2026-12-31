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

/** X11, because Chrome 145 never finished starting on the Wayland session measured. */
const LINUX_ARGS = [
  "--enable-unsafe-webgpu",
  "--enable-features=Vulkan,WebGPU",
  "--use-angle=vulkan",
  "--ignore-gpu-blocklist",
  "--ozone-platform=x11",
];

/** Vulkan and X11 exist on Linux only; elsewhere Chrome picks its own backend. */
export const chromeArgs = (platform = process.platform) => (platform === "linux" ? LINUX_ARGS : []);

export const launchChrome = (chromium, { headless = false, env } = {}) =>
  chromium.launch({
    channel: "chrome",
    headless,
    env,
    args: chromeArgs(),
  });
