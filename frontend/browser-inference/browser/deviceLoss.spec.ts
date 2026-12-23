/**
 * A real GPU device, destroyed under a runtime that is using it.
 *
 * The vitest suite holds the worker to what a lost device must do with a fake one. Only a real
 * adapter can show that ONNX Runtime publishes its device where the worker looks for it. Gated
 * exactly as `efficientSamWebgpu.spec.ts` is: `VISIONSET_WEBGPU=1` for the launch flags, and
 * `VISIONSET_REQUIRE_WEBGPU=1` to fail instead of skipping without an adapter.
 */
import { expect, test } from "@playwright/test";

import { modelArgument, openHarness } from "./_support.ts";
import { SAMPLE_INPUT, SAMPLE_OUTPUT, tinyAddGraph } from "./tinyGraph.ts";

const WEBGPU_REQUIRED = process.env["VISIONSET_REQUIRE_WEBGPU"] === "1";
type Adapter = typeof import("../src/browser/index.ts");
type Core = typeof import("../src/index.ts");

test("a destroyed device ends the runtime with device-lost", async ({ page }) => {
  // The worker has no handle to give out, so the device is caught as ONNX Runtime asks for it.
  await page.route("**/dist/browser/worker.js", async (route) => {
    const response = await route.fetch();
    const catchDevice = `{
      const request = GPUAdapter.prototype.requestDevice;
      GPUAdapter.prototype.requestDevice = async function (...args) {
        return (self.__device = await request.apply(this, args));
      };
    }\n`;
    await route.fulfill({ response, body: catchDevice + (await response.text()) });
  });
  await openHarness(page);
  const usable = await page.evaluate(
    async () => (await navigator.gpu?.requestAdapter().catch(() => null)) != null,
  );
  if (!usable) {
    test.skip(!WEBGPU_REQUIRED, "no WebGPU adapter");
    throw new Error("VISIONSET_REQUIRE_WEBGPU=1, but the browser has no adapter");
  }

  const input = [...SAMPLE_INPUT];
  const before = await page.evaluate(
    async ({ model, input }) => {
      const url = "/dist/browser/index.js";
      const { createInferenceRuntime } = (await import(url)) as Adapter;
      const runtime = createInferenceRuntime({ policy: "require-webgpu" });
      const graph = await runtime.loadGraph(Uint8Array.from(model));
      const run = () => runtime.run(graph, { x: { data: Float32Array.from(input), dims: [1, 4] } });
      const answer = Array.from((await run())["y"]!.data);
      (globalThis as unknown as { __run: typeof run }).__run = run;
      return answer;
    },
    { model: modelArgument(tinyAddGraph()), input },
  );
  expect(before).toEqual([...SAMPLE_OUTPUT]);

  const [worker] = page.workers();
  await worker!.evaluate(async () => {
    const device = (globalThis as unknown as { __device: GPUDevice }).__device;
    device.destroy();
    await device.lost;
  });

  const codes = await page.evaluate(async () => {
    const url = "/dist/index.js";
    const { isInferenceRuntimeError } = (await import(url)) as Core;
    const { __run } = globalThis as unknown as { __run: () => Promise<unknown> };
    const codeOf = () =>
      __run().then(
        () => "answered",
        (error: unknown) => (isInferenceRuntimeError(error) ? error.code : String(error)),
      );
    return [await codeOf(), await codeOf()];
  });
  expect(codes).toEqual(["device-lost", "device-lost"]);
});
