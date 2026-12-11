import type { QueryClient } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { JSX, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { VisionSetDataProvider } from "./VisionSetDataProvider";
import {
  DepthBufferError,
  decodeDepth,
  depthKeys,
  depthLossProse,
  useAssetDepth,
  useAssetDepthData,
  useAttachDepth,
  useClearDepth,
} from "./depthQueries";
import { refusalProse } from "./refusals";
import { ApiError } from "./errors";
import { harnessClient, harnessQueryClient } from "../testing/dataHarness";

const SCOPE = Symbol("depth");
const PROJECT = "p1";
const ASSET = "a1";

function buffer(width: number, height: number, values: readonly number[], magic = "VSDEPTH1"): ArrayBuffer {
  const out = new ArrayBuffer(16 + values.length * 4);
  const view = new DataView(out);
  for (let at = 0; at < 8; at += 1) view.setUint8(at, magic.charCodeAt(at));
  view.setUint32(8, width, true);
  view.setUint32(12, height, true);
  values.forEach((value, at) => view.setFloat32(16 + at * 4, value, true));
  return out;
}

describe("decodeDepth", () => {
  it("reads little-endian width, height and metres in row-major order", () => {
    const decoded = decodeDepth(buffer(3, 2, [1, 2, 3, 4, 5, 6.5]));
    expect(decoded.width).toBe(3);
    expect(decoded.height).toBe(2);
    expect([...decoded.values]).toEqual([1, 2, 3, 4, 5, 6.5]);
  });

  it("reads a width that needs more than one byte", () => {
    const decoded = decodeDepth(buffer(258, 1, new Array<number>(258).fill(2)));
    expect(decoded.width).toBe(258);
    expect(decoded.height).toBe(1);
  });

  it("keeps NaN as the invalid marker", () => {
    const decoded = decodeDepth(buffer(2, 1, [Number.NaN, 4]));
    expect(Number.isNaN(decoded.values[0])).toBe(true);
    expect(decoded.values[1]).toBe(4);
  });

  it("refuses another magic", () => {
    expect(() => decodeDepth(buffer(1, 1, [1], "VSDEPTH2"))).toThrow(DepthBufferError);
  });

  it("refuses a body shorter than its header", () => {
    expect(() => decodeDepth(new ArrayBuffer(10))).toThrow(DepthBufferError);
  });

  it("refuses a length the header does not name", () => {
    expect(() => decodeDepth(buffer(2, 2, [1, 2, 3]))).toThrow(DepthBufferError);
    expect(() => decodeDepth(buffer(1, 1, [1, 2]))).toThrow(DepthBufferError);
  });
});

describe("depth hooks", () => {
  const requests: Request[] = [];
  let descriptorStatus = 200;
  let queryClient: QueryClient;

  const DESCRIPTOR = {
    asset_id: ASSET,
    content_hash: "h",
    created_at: "2026-12-10T00:00:00.000000Z",
    height: 1,
    width: 2,
    max_depth_m: 4,
    min_depth_m: 3,
    source: null,
    origin: "imported",
    valid_pixel_count: 2,
  };

  beforeEach(() => {
    requests.length = 0;
    descriptorStatus = 200;
    queryClient = harnessQueryClient();
    vi.stubGlobal("fetch", async (request: Request) => {
      requests.push(request);
      const path = new URL(request.url).pathname;
      const json = (status: number, body: unknown) =>
        new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
      if (request.method === "GET" && path.endsWith("/depth/data")) {
        return new Response(buffer(2, 1, [3, 4]), { status: 200, headers: { "content-type": "application/octet-stream" } });
      }
      if (request.method === "GET") {
        return descriptorStatus === 200
          ? json(200, DESCRIPTOR)
          : json(404, { code: "DEPTH_NOT_FOUND", message: "no depth" });
      }
      if (request.method === "PUT") return json(200, { depth: DESCRIPTOR, losses: [{ kind: "ray_to_z", reason: "r" }] });
      return new Response(null, { status: 204 });
    });
  });

  afterEach(() => vi.unstubAllGlobals());

  function wrapper({ children }: { children: ReactNode }): JSX.Element {
    return (
      <VisionSetDataProvider client={harnessClient()} scope={SCOPE} makeQueryClient={() => queryClient}>
        {children}
      </VisionSetDataProvider>
    );
  }

  it("resolves a missing depth map to null, not an error", async () => {
    descriptorStatus = 404;
    const { result } = renderHook(() => useAssetDepth(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toBeNull();
  });

  it("surfaces any other refusal", async () => {
    vi.stubGlobal("fetch", async () =>
      new Response(JSON.stringify({ code: "ASSET_NOT_FOUND", message: "gone" }), {
        status: 404,
        headers: { "content-type": "application/json" },
      }),
    );
    const { result } = renderHook(() => useAssetDepth(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect((result.current.error as ApiError).code).toBe("ASSET_NOT_FOUND");
  });

  it("reads the descriptor and decodes the samples", async () => {
    const descriptor = renderHook(() => useAssetDepth(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(descriptor.result.current.data?.valid_pixel_count).toBe(2));
    const data = renderHook(() => useAssetDepthData(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(data.result.current.isSuccess).toBe(true));
    expect([...data.result.current.data!.values]).toEqual([3, 4]);
  });

  it("does not ask for samples while disabled", () => {
    renderHook(() => useAssetDepthData(PROJECT, ASSET, false), { wrapper });
    expect(requests).toHaveLength(0);
  });

  it("sends the attach as multipart with its options and keeps the answer as the descriptor", async () => {
    const descriptor = renderHook(() => useAssetDepth(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(descriptor.result.current.isSuccess).toBe(true));
    const reads = () => requests.filter((request) => request.method === "GET").length;
    const before = reads();
    const attach = renderHook(() => useAttachDepth(PROJECT, ASSET), { wrapper });
    let answer: Awaited<ReturnType<typeof attach.result.current.mutateAsync>> | undefined;
    await act(async () => {
      answer = await attach.result.current.mutateAsync({
        file: new File(["x"], "d.png"),
        convention: "ray",
        scale: 0.001,
        invalidValue: 0,
        source: "lidar",
        measured: true,
      });
    });
    expect(answer?.losses[0]?.kind).toBe("ray_to_z");
    const put = requests.find((request) => request.method === "PUT")!;
    const form = await put.clone().formData();
    expect(form.get("convention")).toBe("ray");
    expect(form.get("scale")).toBe("0.001");
    expect(form.get("invalid_value")).toBe("0");
    expect(form.get("source")).toBe("lidar");
    expect(form.get("measured")).toBe("true");
    expect(form.get("file")).not.toBeNull();
    expect(reads()).toBe(before);
    expect(queryClient.getQueryData(depthKeys.descriptor(PROJECT, ASSET))).toEqual(DESCRIPTOR);
  });

  it("marks the data query stale after an attach", async () => {
    const data = renderHook(() => useAssetDepthData(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(data.result.current.isSuccess).toBe(true));
    const before = requests.length;
    const attach = renderHook(() => useAttachDepth(PROJECT, ASSET), { wrapper });
    await act(async () => {
      await attach.result.current.mutateAsync({ file: new File(["x"], "d.png"), convention: "z" });
    });
    await waitFor(() => expect(requests.filter((r) => r.url.endsWith("/depth/data")).length).toBe(2));
    expect(requests.length).toBeGreaterThan(before);
  });

  it("asks for nothing while the asset says it carries no map", () => {
    const { result } = renderHook(() => useAssetDepth(PROJECT, ASSET, false), { wrapper });
    expect(result.current.fetchStatus).toBe("idle");
    expect(requests).toHaveLength(0);
  });

  it("asks once the asset's flag turns true", async () => {
    const { result, rerender } = renderHook(({ hasDepth }) => useAssetDepth(PROJECT, ASSET, hasDepth), {
      wrapper,
      initialProps: { hasDepth: false },
    });
    expect(requests).toHaveLength(0);
    rerender({ hasDepth: true });
    await waitFor(() => expect(result.current.data?.valid_pixel_count).toBe(2));
    expect(requests.map((request) => new URL(request.url).pathname)).toEqual([`/projects/${PROJECT}/assets/${ASSET}/depth`]);
  });

  it("forgets the map after a clear without asking for it again, and refreshes the listings", async () => {
    const descriptor = renderHook(() => useAssetDepth(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(descriptor.result.current.isSuccess).toBe(true));
    const data = renderHook(() => useAssetDepthData(PROJECT, ASSET, true), { wrapper });
    await waitFor(() => expect(data.result.current.isSuccess).toBe(true));
    data.unmount();
    seedListings();
    const reads = requests.filter((request) => request.method === "GET").length;
    const clear = renderHook(() => useClearDepth(PROJECT, ASSET), { wrapper });
    await act(async () => {
      await expect(clear.result.current.mutateAsync()).resolves.toBeUndefined();
    });
    expect(requests.some((request) => request.method === "DELETE")).toBe(true);
    expect(queryClient.getQueryData(depthKeys.descriptor(PROJECT, ASSET))).toBeNull();
    expect(queryClient.getQueryState(depthKeys.data(PROJECT, ASSET))).toBeUndefined();
    expect(requests.filter((request) => request.method === "GET")).toHaveLength(reads);
    expectRefreshed();
  });

  it("refreshes the listings after an attach, so their has_depth follows", async () => {
    seedListings();
    const attach = renderHook(() => useAttachDepth(PROJECT, ASSET), { wrapper });
    await act(async () => {
      await attach.result.current.mutateAsync({ file: new File(["x"], "d.png"), convention: "z" });
    });
    expect(queryClient.getQueryData(depthKeys.descriptor(PROJECT, ASSET))).toEqual(DESCRIPTOR);
    expectRefreshed();
  });

  const LISTINGS = [
    ["projects", PROJECT, "assets", "all", 0, "any"],
    ["batches", "b1", "assets", "job", "j1"],
    ["datasets", "d1", "assets", 0, "all"],
  ] as const;
  const UNRELATED = [
    ["projects", "other", "assets", "all", 0, "any"],
    ["batches", "b1", "jobs"],
  ] as const;

  function seedListings(): void {
    for (const key of [...LISTINGS, ...UNRELATED]) queryClient.setQueryData(key, { items: [], total: 0 });
  }

  function expectRefreshed(): void {
    for (const key of LISTINGS) expect(queryClient.getQueryState(key)?.isInvalidated, key.join("/")).toBe(true);
    for (const key of UNRELATED) expect(queryClient.getQueryState(key)?.isInvalidated, key.join("/")).toBe(false);
  }
});

describe("depth prose", () => {
  it.each([
    ["DEPTH_NOT_FOUND", /no depth map/i],
    ["DEPTH_MAP_INVALID", /NaN/],
    ["DEPTH_RESOLUTION_MISMATCH", /same size/i],
    ["DEPTH_NOT_APPLICABLE", /point-cloud/i],
  ])("has a sentence for %s that is not the server's message", (code, expected) => {
    const prose = refusalProse(new ApiError({ code, message: "server wording" }));
    expect(prose).toMatch(expected);
    expect(prose).not.toContain("server wording");
  });

  it("describes each loss kind", () => {
    expect(depthLossProse({ kind: "ray_to_z", reason: "r" })).toMatch(/camera axis/);
    expect(depthLossProse({ kind: "integer_counts", reason: "r" })).toMatch(/metres/);
    expect(depthLossProse({ kind: "model_resampled", reason: "r" })).toMatch(/resampled onto the picture/);
  });
});
