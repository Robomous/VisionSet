import assert from "node:assert/strict";
import { test } from "node:test";
import {
  configOf, createClip, latencyOf, parseGpuMemory, parseStatus, percentile, seedFrameOf, tableOf, windowsOf,
} from "../../scripts/browser_models/sam21/bench_lib.mjs";

const steps = (...values) => values.map((ms, i) => ({ frame: i, ms, memoryBytes: (i + 1) * 2 ** 20 }));

test("a provider picks its own policy and length, and bad arguments are refused", () => {
  const given = { scratch: "/s", provider: "webgpu" };
  assert.deepEqual(configOf(given), {
    provider: "webgpu", policy: "require-webgpu", frames: 120, objects: 1, width: 1280, height: 720,
  });
  const wasm = configOf({ scratch: "/s", provider: "wasm", "max-memory-bytes": "4096" });
  assert.deepEqual([wasm.policy, wasm.frames, wasm.maxMemoryBytes], ["wasm-only", 5, 4096]);
  assert.throws(() => configOf({ provider: "wasm" }), /--scratch/);
  assert.throws(() => configOf({ scratch: "/s", provider: "cpu" }), /--provider/);
  for (const frames of ["2", "-5", "1.5", "1e3", "many", ""]) {
    assert.throws(() => configOf({ ...given, frames }), /--frames/);
  }
});

test("percentiles are measured values, and a short run has no p95", () => {
  const values = Array.from({ length: 20 }, (_, i) => 20 - i);
  assert.equal(percentile(values, 0.5), 10);
  assert.equal(latencyOf(values).p95, 19);
  assert.equal(latencyOf(values).max, 20);
  const few = latencyOf([3, 1, 2]);
  assert.deepEqual([few.median, few.p95, few.max], [2, null, 3]);
  assert.match(few.p95Reason, /3 steps/);
  assert.equal(percentile([], 0.5), null);
});

test("windows cover every step once, in order", () => {
  const windows = windowsOf(steps(1, 2, 3, 4, 5, 6, 90), 3);
  assert.deepEqual(windows.map((w) => [w.firstStep, w.lastStep]), [[1, 2], [3, 4], [5, 7]]);
  assert.deepEqual([windows[2].medianMs, windows[2].maxMs, windows[2].maxMemoryBytes], [6, 90, 7 * 2 ** 20]);
  assert.equal(windowsOf(steps(1, 2)).length, 2);
  assert.deepEqual(windowsOf([]), []);
});

test("process memory is bytes, and null when it is not there", () => {
  assert.deepEqual(parseStatus("Name:\tchrome\nVmHWM:\t    2048 kB\nVmRSS:\t    1024 kB\n"), {
    rss: 2 ** 20, peak: 2 ** 21,
  });
  assert.deepEqual(parseStatus(""), { rss: null, peak: null });
});

test("GPU memory is summed for one process only, over every GPU", () => {
  const entry = (pid, used) =>
    `<process_info><pid>${pid}</pid><used_memory>${used}</used_memory></process_info>`;
  const xml = entry(7, "100 MiB") + entry(77, "5 MiB") + entry(7, "20 MiB") + entry(8, "N/A");
  assert.equal(parseGpuMemory(xml, 7), 120 * 2 ** 20);
  assert.equal(parseGpuMemory(xml, 8), null);
  assert.equal(parseGpuMemory(xml, 9), null);
});

test("the clip repeats itself, moves, and seeds on the discs it draws", () => {
  const size = { width: 96, height: 64, objects: 2 };
  const clip = createClip(size);
  const middle = seedFrameOf(9);
  assert.equal(middle, 4);
  assert.deepEqual(clip.frame(middle), createClip(size).frame(middle));
  assert.notDeepEqual(clip.frame(0).rgb, clip.frame(middle).rgb);
  for (const object of [0, 1]) {
    for (const frame of [0, 24, 72]) {
      const [x0, y0, x1, y1] = clip.box(object, frame);
      assert.ok(x0 >= 0 && y0 >= 0 && x1 <= size.width && y1 <= size.height && x0 < x1 && y0 < y1);
      const boxed = new Uint8Array(size.width * size.height).map((_, at) => {
        const x = (at % size.width) + 0.5;
        const y = Math.floor(at / size.width) + 0.5;
        return x > x0 && x < x1 && y > y0 && y < y1 ? 1 : 0;
      });
      const iou = clip.iou(object, frame, boxed);
      assert.ok(Math.abs(iou - Math.PI / 4) < 0.06, `${iou}`);
      assert.equal(clip.iou(object, frame, new Uint8Array(boxed.length)), 0);
    }
  }
});

test("the table prints what is unknown as unknown, even for a run that never stepped", () => {
  const text = tableOf({
    config: configOf({ scratch: "/s", provider: "webgpu" }),
    result: { loadMs: null, steps: [], windows: [] },
    processes: { renderer: { baseline: 2 ** 20, peak: 2 ** 21 }, gpu: { baseline: null, peak: null } },
    gpuMemory: { baseline: null, peak: null },
  });
  assert.match(text, /renderer process 1\.0 MiB before load, peak 2\.0 MiB/);
  assert.match(text, /GPU memory +- MiB before load, peak - MiB/);
});
