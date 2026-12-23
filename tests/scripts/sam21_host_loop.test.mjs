// The JavaScript port of the SAM 2.1 host loop. The selection cases are the ones
// `tests/browser_models/test_sam21_host_loop.py` holds the Python loop to.
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  boxSeed, carry, frameLogits, frameMask, maskSeed, pointSeed, preprocess, resizeBilinear, selectMemories,
  selectPointers,
} from "../../scripts/browser_models/sam21/host_loop.mjs";

const range = (from, to) => Array.from({ length: to - from }, (_, i) => from + i);
const close = (actual, expected) => {
  assert.equal(actual.length, expected.length);
  expected.forEach((value, i) => assert.ok(Math.abs(actual[i] - value) < 1e-6, `${i}: ${actual[i]}`));
};

test("the bank grows with the frames that exist", () => {
  assert.deepEqual(selectMemories(1, 0, []), { frames: [0], slots: [0] });
  assert.deepEqual(selectMemories(3, 0, [1, 2]), { frames: [0, 1, 2], slots: [0, 5, 6] });
});

test("the bank keeps the seed and the six nearest frames", () => {
  assert.deepEqual(selectMemories(11, 0, range(1, 11)), {
    frames: [0, 5, 6, 7, 8, 9, 10],
    slots: [0, 1, 2, 3, 4, 5, 6],
  });
});

test("the bank measures distance backwards too", () => {
  assert.deepEqual(selectMemories(8, 11, [10, 9]), { frames: [11, 10, 9], slots: [0, 5, 6] });
});

test("pointer offsets are scaled by the clip length, up to sixteen", () => {
  const short = selectPointers(3, 0, [1, 2], 12);
  assert.deepEqual(short.frames, [0, 2, 1]);
  close(short.offsets, [3 / 11, 1 / 11, 2 / 11]);

  const long = selectPointers(40, 0, range(1, 40), 100);
  assert.deepEqual(long.frames, [0, ...range(25, 40).reverse()]);
  close([long.offsets[0], long.offsets.at(-1)], [40 / 15, 1]);
});

// Expected values from torch.nn.functional.interpolate(mode="bilinear", align_corners=False).
test("resizing samples at half-pixel centres, and widens its filter only with antialias", () => {
  const row = (width) => ({ width, height: 1 });
  close(resizeBilinear([0, 10], row(2), row(4)), [0, 2.5, 7.5, 10]);
  const six = [0, 6, 0, 12, 0, 18];
  close(resizeBilinear(six, row(6), row(2), { antialias: false }), [6, 0]);
  close(resizeBilinear(six, row(6), row(2)), [3.75, 7.5]);
});

test("8-bit pixels are rounded after each pass, columns before rows", () => {
  const size = { width: 2, height: 2 };
  const target = { width: 4, height: 4 };
  // 0.375 unrounded, and 0 with rows first; torchvision's resize of these uint8 pixels says 1.
  assert.equal(resizeBilinear([0, 0, 1, 3], size, target, { round: true })[5], 1);
  assert.equal(resizeBilinear([0, 0, 1, 3], size, target)[5], 0.375);
});

test("a frame is normalised per channel, without its alpha", () => {
  const { data, dims } = preprocess(new Uint8Array([255, 0, 51, 7]), { width: 1, height: 1 });
  assert.deepEqual(dims, [1, 3, 1024, 1024]);
  const area = 1024 * 1024;
  close([data[0], data[area], data[2 * area]], [
    (1 - 0.485) / 0.229, -0.456 / 0.224, (0.2 - 0.406) / 0.225,
  ]);
});

test("seeds are scaled to the model's frame, and one that names no object is refused", () => {
  const size = { width: 512, height: 256 };
  const box = boxSeed([1, 2, 3, 4], size);
  assert.deepEqual([...box.points.data], [2, 8, 6, 16]);
  assert.deepEqual([...box.labels.data], [2, 3]);

  const half = maskSeed([1, 0], { width: 2, height: 1 }).mask.data;
  assert.equal(half.reduce((a, b) => a + b, 0), 512 * 1024);

  assert.throws(() => maskSeed([0, 0], { width: 2, height: 1 }), /empty/);
  assert.throws(() => pointSeed([], [], size), /at least one/);
  assert.throws(() => pointSeed([[1, 2]], [1, 0], size), /one label per point/);
});

// Expected values from torch.nn.functional.interpolate(mode="bilinear"), straight to the frame.
test("logits reach the frame in one step, not through 1024 px", () => {
  const lowRes = Float32Array.from({ length: 256 * 256 }, (_, i) => ((i * 7919) % 101) - 50);
  const lifted = frameLogits(lowRes, { width: 5, height: 1 });
  [-40.89999, 7.999817, 16.5, -5.300125, -17.00055].forEach((value, i) => {
    assert.ok(Math.abs(lifted[i] - value) < 1e-3, `${i}: ${lifted[i]}`);
  });
});

test("a mask is lifted to the frame and cut at zero", () => {
  const lowRes = new Float32Array(256 * 256).map((_, i) => (i % 256 < 128 ? 3 : -3));
  assert.deepEqual([...frameMask(lowRes, { width: 4, height: 2 })], [1, 1, 0, 0, 1, 1, 0, 0]);
});

/** Graphs that answer with the number of the frame they were asked about. */
const fakeGraphs = () => {
  const calls = [];
  const tensor = (value, dims) => ({
    type: "float32", data: new Float32Array(dims.reduce((a, b) => a * b, 1)).fill(value), dims,
  });
  let at;
  const run = async (name, ...inputs) => {
    calls.push({ name, at: name === "vision_encoder" ? inputs[0].frame : at, inputs });
    if (name === "vision_encoder") {
      at = inputs[0].frame;
      return ["embeddings", "no_memory", "high_0", "high_1"].map((tag) => ({ tag }));
    }
    if (name === "mask_prompt") return [tensor(1, [1]), tensor(at, [1])];
    if (name === "memory_attention") return [{ tag: "conditioned" }];
    if (name === "memory_encoder") return [tensor(at, [1, 1])];
    return [tensor(at, [1]), tensor(1, [1, 1]), tensor(at, [1, 1]), tensor(5, [1, 1])];
  };
  return { calls, run };
};

const track = async (seed, seedFrame, numFrames) => {
  const { calls, run } = fakeGraphs();
  const steps = [];
  for await (const step of carry(run, numFrames, (frame) => ({ frame }), seed, seedFrame)) {
    steps.push(step);
  }
  return { calls, steps };
};

test("the backward pass attends to the seed and to what the forward pass tracked", async () => {
  const { calls, steps } = await track(boxSeed([0, 0, 1, 1], { width: 4, height: 4 }), 2, 5);
  assert.deepEqual(steps.map((step) => step.frame), [2, 3, 4, 1, 0]);

  const attended = calls
    .filter((call) => call.name === "memory_attention")
    .map(({ at, inputs: [, memory, slots, pointer, offsets] }) => ({
      at,
      memories: [...memory.data],
      slots: [...slots.data].map(Number),
      pointers: [...pointer.data],
      distances: [...offsets.data].map((value) => Math.round(value * 4)),
    }));
  assert.deepEqual(attended, [
    { at: 3, memories: [2], slots: [0], pointers: [2], distances: [1] },
    { at: 4, memories: [2, 3], slots: [0, 6], pointers: [2, 3], distances: [2, 1] },
    { at: 1, memories: [2, 4, 3], slots: [0, 4, 5], pointers: [2, 3, 4], distances: [1, 2, 3] },
    { at: 0, memories: [2, 4, 3, 1], slots: [0, 3, 4, 6], pointers: [2, 1, 3, 4], distances: [2, 1, 3, 4] },
  ]);
});

test("each kind of frame prompts the decoder its own way", async () => {
  const size = { width: 4, height: 4 };
  const asked = async (seed) => {
    const { calls, steps } = await track(seed, 0, 2);
    const decoded = calls.filter((call) => call.name === "mask_decoder").map(({ inputs }) => ({
      on: inputs[0].tag,
      labels: [...inputs[4].data],
      hasMask: inputs[6].data[0],
      multimask: inputs[7].data[0],
    }));
    const prompted = calls
      .filter((call) => call.name === "memory_encoder")
      .map(({ inputs }) => inputs[3].data[0]);
    return { decoded, prompted, score: steps[0].objectScore };
  };
  const tracked = { on: "conditioned", labels: [-1], hasMask: 0, multimask: 1 };

  assert.deepEqual(await asked(boxSeed([0, 0, 1, 1], size)), {
    decoded: [{ on: "no_memory", labels: [2, 3], hasMask: 0, multimask: 0 }, tracked],
    prompted: [1, 0],
    score: 5,
  });
  assert.deepEqual((await asked(pointSeed([[1, 1]], [1], size))).decoded[0], {
    on: "no_memory", labels: [1], hasMask: 0, multimask: 1,
  });
  assert.deepEqual(await asked(maskSeed(new Uint8Array(16).fill(1), size)), {
    decoded: [{ on: "embeddings", labels: [-1], hasMask: 1, multimask: 0 }, tracked],
    prompted: [1, 0],
    score: 10,
  });
});

test("a seeded frame outside the clip is refused", async () => {
  await assert.rejects(track(boxSeed([0, 0, 1, 1], { width: 4, height: 4 }), 5, 5), /not one of 5/);
});
