import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";

// WebGPU is off by default in Firefox on Linux.
const PREFS = {
  "dom.webgpu.enabled": true,
  "gfx.webgpu.ignore-blocklist": true,
  "browser.aboutwelcome.enabled": false,
  "browser.shell.checkDefaultBrowser": false,
  "datareporting.policy.dataSubmissionEnabled": false,
};

/** The snap package can only read a profile kept under its own directory. */
const profileRoot = () => {
  const snap = path.join(os.homedir(), "snap", "firefox", "common");
  return existsSync(snap) ? snap : os.tmpdir();
};

/** Opens `url` in the installed Firefox with a throwaway profile; no automation protocol is used. */
export const launchFirefox = async (url, { headless = false, env = process.env } = {}) => {
  const profile = await mkdtemp(path.join(profileRoot(), "temporal-eval-"));
  const prefs = Object.entries(PREFS).map(([k, v]) => `user_pref(${JSON.stringify(k)}, ${v});\n`);
  await writeFile(path.join(profile, "user.js"), prefs.join(""));
  const args = ["--no-remote", "--profile", profile, ...(headless ? ["--headless"] : []), url];
  const child = spawn("firefox", args, { detached: true, stdio: "ignore", env });
  const exited = new Promise((resolve) => {
    child.once("exit", resolve);
    child.once("error", resolve);
  });
  return {
    exited,
    close: async () => {
      try {
        process.kill(-child.pid, "SIGTERM");
      } catch {
        // Already gone.
      }
      await Promise.race([exited, new Promise((resolve) => setTimeout(resolve, 10000))]);
      await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });
    },
  };
};
