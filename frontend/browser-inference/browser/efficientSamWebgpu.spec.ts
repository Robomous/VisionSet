/**
 * EfficientSAM-Ti on WebGPU, measured against the same reference as WebAssembly.
 *
 * `efficientSam.spec.ts` proves the admitted graphs on the WASM path and, for WebGPU, only
 * that the policy answers honestly. This file is the other half of the claim: that the
 * graphs *executed on a WebGPU adapter* give the answer the Python reference gives. Each
 * artifact/runtime pair is its own claim, so WASM's success is never read as WebGPU's.
 *
 * It needs a real adapter. Headless Chromium has none unless `VISIONSET_WEBGPU=1` adds the
 * launch flags (see `playwright.inference.config.ts`), and a machine without a GPU skips
 * here rather than passing. `VISIONSET_REQUIRE_WEBGPU=1` turns that skip into a failure, for
 * the run whose point is to record WebGPU evidence.
 *
 * `reference.json` holds the mask's digest, not the mask. The WASM run in the same page
 * therefore carries the comparison: its mask digest is asserted equal to the reference's, so
 * the IoU between the WebGPU mask and the WASM mask is the IoU against the reference.
 */

import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

import { modelArgument, openHarness } from "./_support.ts";
import { referenceImage } from "./fixtureImage.ts";

const HERE = import.meta.dirname;
const ARTIFACTS_DIR = path.resolve(HERE, "..", "model-artifacts", "efficientsam-ti");
const REFERENCE_PATH = path.join(ARTIFACTS_DIR, "reference.json");
const HAS_ARTIFACTS =
  existsSync(path.join(ARTIFACTS_DIR, "encoder.onnx")) &&
  existsSync(path.join(ARTIFACTS_DIR, "decoder.onnx")) &&
  existsSync(REFERENCE_PATH);

const WEBGPU_REQUIRED = process.env["VISIONSET_REQUIRE_WEBGPU"] === "1";

interface ReferenceCase {
  readonly name: string;
  readonly positive_points: readonly (readonly [number, number])[];
  readonly confidence: number;
  readonly mask_sha256: string;
  readonly lit_pixels: number;
}

const REFERENCE = (HAS_ARTIFACTS ? JSON.parse(readFileSync(REFERENCE_PATH, "utf8")) : null) as {
  readonly cases: readonly ReferenceCase[];
} | null;

const ENCODER_URL = "/model-artifacts/efficientsam-ti/encoder.onnx";
const DECODER_URL = "/model-artifacts/efficientsam-ti/decoder.onnx";
const ADAPTER = "/dist/browser/index.js";
const CORE = "/dist/index.js";
type Adapter = typeof import("../src/browser/index.ts");
type Core = typeof import("../src/index.ts");

/** Two backends, one graph: the confidence bound `efficientSam.spec.ts` uses for WASM. */
const CONFIDENCE_TOLERANCE = 5e-3;
/** Boundary pixels may differ between a GPU and a CPU kernel; a different object may not. */
const MASK_IOU_FLOOR = 0.99;

async function adapterOf(page: Page): Promise<{ usable: boolean; description: string }> {
  return page.evaluate(async () => {
    if (!("gpu" in navigator) || navigator.gpu == null) return { usable: false, description: "no navigator.gpu" };
    const adapter = await navigator.gpu.requestAdapter().catch(() => null);
    if (adapter === null) return { usable: false, description: "no adapter" };
    const { vendor, architecture, description } = adapter.info;
    const software = (adapter as { isFallbackAdapter?: boolean }).isFallbackAdapter === true || architecture === "swiftshader";
    return {
      usable: !software,
      description: `${vendor} ${architecture}${description ? ` (${description})` : ""}${software ? " [software]" : ""}`,
    };
  });
}

test.describe("EfficientSAM-Ti on WebGPU", () => {
  test.skip(!HAS_ARTIFACTS, "model-artifacts/efficientsam-ti is not on disk");

  test("executes on a WebGPU adapter and agrees with the reference", async ({ page }) => {
    await openHarness(page);
    const adapter = await adapterOf(page);
    if (!adapter.usable) {
      test.skip(!WEBGPU_REQUIRED, `no usable WebGPU adapter: ${adapter.description}`);
      throw new Error(`VISIONSET_REQUIRE_WEBGPU=1, but the browser has no usable adapter: ${adapter.description}`);
    }

    const image = referenceImage();
    const fixture = {
      adapterUrl: ADAPTER,
      encoderUrl: ENCODER_URL,
      decoderUrl: DECODER_URL,
      width: image.width,
      height: image.height,
      rgb: modelArgument(image.rgb),
      cases: REFERENCE!.cases,
    };

    const run = await page.evaluate(async (fx) => {
      const { createEfficientSamRuntime } = (await import(fx.adapterUrl)) as Adapter;
      const [encoder, decoder] = await Promise.all([
        fetch(fx.encoderUrl).then((response) => response.arrayBuffer()),
        fetch(fx.decoderUrl).then((response) => response.arrayBuffer()),
      ]);
      const hex = async (bytes: Uint8Array) =>
        Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new Uint8Array(bytes))))
          .map((byte) => byte.toString(16).padStart(2, "0"))
          .join("");

      async function answerAll(policy: "require-webgpu" | "wasm-only") {
        const runtime = createEfficientSamRuntime({
          policy,
          encoder: new Uint8Array(encoder.slice(0)),
          decoder: new Uint8Array(decoder.slice(0)),
        });
        const providers = await runtime.ready();
        const t0 = performance.now();
        const prepared = await runtime.prepareImage({ width: fx.width, height: fx.height, rgb: Uint8Array.from(fx.rgb) });
        const prepareMs = performance.now() - t0;
        const answers = [];
        for (const referenceCase of fx.cases) {
          const t1 = performance.now();
          const segmentation = await runtime.suggest(prepared, { positive: referenceCase.positive_points, negative: [] });
          answers.push({
            confidence: segmentation.confidence,
            mask: segmentation.mask,
            digest: await hex(segmentation.mask),
            suggestMs: performance.now() - t1,
          });
        }
        runtime.dispose();
        return { providers, prepareMs, answers };
      }

      const gpu = await answerAll("require-webgpu");
      const wasm = await answerAll("wasm-only");
      const cases = fx.cases.map((_, index) => {
        const a = gpu.answers[index]!.mask;
        const b = wasm.answers[index]!.mask;
        let intersection = 0;
        let union = 0;
        for (let i = 0; i < a.length; i += 1) {
          intersection += a[i]! & b[i]!;
          union += a[i]! | b[i]!;
        }
        return {
          gpuConfidence: gpu.answers[index]!.confidence,
          wasmConfidence: wasm.answers[index]!.confidence,
          wasmDigest: wasm.answers[index]!.digest,
          gpuDigest: gpu.answers[index]!.digest,
          iou: union === 0 ? 1 : intersection / union,
          gpuSuggestMs: gpu.answers[index]!.suggestMs,
        };
      });
      return {
        gpuProviders: gpu.providers,
        wasmProviders: wasm.providers,
        gpuPrepareMs: gpu.prepareMs,
        wasmPrepareMs: wasm.prepareMs,
        cases,
      };
    }, fixture);

    console.log(
      `[efficientsam webgpu] adapter ${adapter.description}; providers ${JSON.stringify(run.gpuProviders)}; ` +
        `encode ${run.gpuPrepareMs.toFixed(0)}ms (wasm ${run.wasmPrepareMs.toFixed(0)}ms)`,
    );
    expect(run.gpuProviders).toEqual(["webgpu"]);
    expect(run.wasmProviders).toEqual(["wasm"]);

    for (const [index, referenceCase] of REFERENCE!.cases.entries()) {
      const answer = run.cases[index]!;
      const confidenceError = Math.abs(answer.gpuConfidence - referenceCase.confidence);
      console.log(
        `[efficientsam webgpu] case "${referenceCase.name}": confidence ${answer.gpuConfidence.toFixed(6)} vs ` +
          `${referenceCase.confidence.toFixed(6)} (abs error ${confidenceError.toExponential(3)}), IoU vs wasm ` +
          `${answer.iou.toFixed(6)}, mask sha256 ${answer.gpuDigest === referenceCase.mask_sha256 ? "MATCHES" : "differs"}, ` +
          `decode ${answer.gpuSuggestMs.toFixed(1)}ms`,
      );
      expect(answer.wasmDigest).toBe(referenceCase.mask_sha256);
      expect(confidenceError).toBeLessThanOrEqual(CONFIDENCE_TOLERANCE);
      expect(answer.iou).toBeGreaterThanOrEqual(MASK_IOU_FLOOR);
    }
  });

  test("cancels, releases and refuses on WebGPU as it does on WASM", async ({ page }) => {
    await openHarness(page);
    const adapter = await adapterOf(page);
    if (!adapter.usable) {
      test.skip(!WEBGPU_REQUIRED, `no usable WebGPU adapter: ${adapter.description}`);
      throw new Error(`VISIONSET_REQUIRE_WEBGPU=1, but the browser has no usable adapter: ${adapter.description}`);
    }

    const image = referenceImage();
    const fixture = {
      adapterUrl: ADAPTER,
      coreUrl: CORE,
      encoderUrl: ENCODER_URL,
      decoderUrl: DECODER_URL,
      width: image.width,
      height: image.height,
      rgb: modelArgument(image.rgb),
      point: REFERENCE!.cases[0]!.positive_points[0]!,
    };

    const outcome = await page.evaluate(async (fx) => {
      const { createEfficientSamRuntime } = (await import(fx.adapterUrl)) as Adapter;
      const { isInferenceRuntimeError } = (await import(fx.coreUrl)) as Core;
      const codeOf = async (work: Promise<unknown>): Promise<string> => {
        try {
          await work;
          return "did not reject";
        } catch (error) {
          return isInferenceRuntimeError(error) ? error.code : `not a runtime error: ${String(error)}`;
        }
      };
      const [encoder, decoder] = await Promise.all([
        fetch(fx.encoderUrl).then((response) => response.arrayBuffer()),
        fetch(fx.decoderUrl).then((response) => response.arrayBuffer()),
      ]);
      const runtime = createEfficientSamRuntime({
        policy: "require-webgpu",
        encoder: new Uint8Array(encoder),
        decoder: new Uint8Array(decoder),
      });
      await runtime.ready();
      const pixels = () => ({ width: fx.width, height: fx.height, rgb: Uint8Array.from(fx.rgb) });

      const controller = new AbortController();
      const cancelled = runtime.prepareImage(pixels(), { signal: controller.signal });
      controller.abort();
      const cancelledCode = await codeOf(cancelled);

      const prepared = await runtime.prepareImage(pixels());
      const afterCancel = await runtime.suggest(prepared, { positive: [fx.point], negative: [] });

      const superseding = await runtime.prepareImage(pixels());
      const supersededCode = await codeOf(runtime.suggest(prepared, { positive: [fx.point], negative: [] }));
      const stillAnswers = await runtime.suggest(superseding, { positive: [fx.point], negative: [] });

      const outstanding = runtime.suggest(superseding, { positive: [fx.point], negative: [] });
      runtime.dispose();
      return {
        cancelledCode,
        afterCancelLit: afterCancel.mask.reduce((sum, value) => sum + value, 0),
        supersededCode,
        stillAnswersLit: stillAnswers.mask.reduce((sum, value) => sum + value, 0),
        outstandingCode: await codeOf(outstanding),
        afterDisposeCode: await codeOf(runtime.suggest(superseding, { positive: [fx.point], negative: [] })),
      };
    }, fixture);

    expect(outcome.cancelledCode).toBe("cancelled");
    expect(outcome.afterCancelLit).toBeGreaterThan(0);
    expect(outcome.supersededCode).toBe("image-superseded");
    expect(outcome.stillAnswersLit).toBeGreaterThan(0);
    expect(outcome.outstandingCode).toBe("disposed");
    expect(outcome.afterDisposeCode).toBe("disposed");
  });
});
