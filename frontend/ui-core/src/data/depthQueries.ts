/**
 * The depth map an image asset may carry: its descriptor, its samples, and the two writes.
 *
 * An asset with no depth map is an ordinary answer, so the descriptor query resolves to
 * `null` for `DEPTH_NOT_FOUND` rather than entering an error state. Every other refusal
 * still throws. Keys name only the project and asset, which no depth write can rename;
 * invalidating the `depth` prefix refreshes the descriptor and the samples together.
 */
import { useMutation, useQuery, useQueryClient, type UseQueryResult } from "@tanstack/react-query";

import {
  checkClearAssetDepth,
  checkGetAssetDepth,
  checkGetAssetDepthData,
  checkSetAssetDepth,
} from "../generated/checks";
import type { components } from "../generated/api";
import { ApiError, unwrap } from "./errors";
import { useApiClient } from "./VisionSetDataProvider";

export type AssetDepth = components["schemas"]["AssetDepthOut"];
export type DepthAttachment = components["schemas"]["DepthAttachmentOut"];
export type DepthConvention = components["schemas"]["DepthConvention"];

export const depthKeys = {
  all: (projectId: string, assetId: string) => ["projects", projectId, "assets", assetId, "depth"] as const,
  descriptor: (projectId: string, assetId: string) =>
    ["projects", projectId, "assets", assetId, "depth", "descriptor"] as const,
  data: (projectId: string, assetId: string) => ["projects", projectId, "assets", assetId, "depth", "data"] as const,
};

export const DEPTH_NOT_FOUND = "DEPTH_NOT_FOUND";

const LOSS_PROSE: Record<components["schemas"]["DepthLossKind"], string> = {
  ray_to_z: "Distances along each ray were converted to depth along the camera axis.",
  integer_counts: "Integer counts were converted to metres, so the map keeps only that resolution.",
};

/** What one conversion gave up, in words. */
export function depthLossProse(loss: components["schemas"]["DepthLossOut"]): string {
  return LOSS_PROSE[loss.kind];
}

export interface DepthSamples {
  readonly width: number;
  readonly height: number;
  /** Metres, row-major; `NaN` where there is no measurement. */
  readonly values: Float32Array;
}

const MAGIC = "VSDEPTH1";
const HEADER_BYTES = MAGIC.length + 8;

export class DepthBufferError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "DepthBufferError";
  }
}

export function decodeDepth(buffer: ArrayBuffer): DepthSamples {
  if (buffer.byteLength < HEADER_BYTES) throw new DepthBufferError("The depth data is shorter than its header.");
  const bytes = new Uint8Array(buffer);
  for (let at = 0; at < MAGIC.length; at += 1) {
    if (bytes[at] !== MAGIC.charCodeAt(at)) throw new DepthBufferError("The depth data is not a VSDEPTH1 buffer.");
  }
  const view = new DataView(buffer);
  const width = view.getUint32(MAGIC.length, true);
  const height = view.getUint32(MAGIC.length + 4, true);
  const count = width * height;
  if (buffer.byteLength !== HEADER_BYTES + count * 4) {
    throw new DepthBufferError("The depth data does not hold the samples its header names.");
  }
  const values = new Float32Array(count);
  for (let at = 0; at < count; at += 1) values[at] = view.getFloat32(HEADER_BYTES + at * 4, true);
  return { width, height, values };
}

/** The asset's depth descriptor, or `null` when it carries no depth map. */
export function useAssetDepth(
  projectId: string,
  assetId: string,
  enabled = true,
): UseQueryResult<AssetDepth | null, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: depthKeys.descriptor(projectId, assetId),
    enabled,
    queryFn: async () => {
      try {
        return unwrap(
          await client.GET("/projects/{project_id}/assets/{asset_id}/depth", {
            params: { path: { project_id: projectId, asset_id: assetId } },
          }),
          checkGetAssetDepth,
        );
      } catch (error) {
        if (error instanceof ApiError && error.code === DEPTH_NOT_FOUND) return null;
        throw error;
      }
    },
  });
}

/** The asset's decoded samples. Ask only once the descriptor says a map exists. */
export function useAssetDepthData(
  projectId: string,
  assetId: string,
  enabled: boolean,
): UseQueryResult<DepthSamples, Error> {
  const client = useApiClient();
  return useQuery({
    queryKey: depthKeys.data(projectId, assetId),
    enabled,
    queryFn: async ({ signal }) => {
      const result = await client.GET("/projects/{project_id}/assets/{asset_id}/depth/data", {
        params: { path: { project_id: projectId, asset_id: assetId } },
        accept: "blob",
        signal,
      });
      const blob = unwrap(result, checkGetAssetDepthData);
      return decodeDepth(await blob.arrayBuffer());
    },
  });
}

export interface DepthAttachInput {
  readonly file: File | Blob;
  readonly convention: DepthConvention;
  readonly scale?: number;
  readonly invalidValue?: number;
  readonly source?: string;
}

/** Attach or replace the depth map. The answer's `losses` say what the conversion gave up. */
export function useAttachDepth(projectId: string, assetId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async (input: DepthAttachInput) =>
      unwrap(
        await client.PUT("/projects/{project_id}/assets/{asset_id}/depth", {
          params: { path: { project_id: projectId, asset_id: assetId } },
          body: {
            file: input.file as unknown as string,
            convention: input.convention,
            scale: input.scale,
            invalid_value: input.invalidValue,
            source: input.source,
          },
          encode: "multipart",
        }),
        checkSetAssetDepth,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: depthKeys.all(projectId, assetId) }),
  });
}

/** Remove the depth map. */
export function useClearDepth(projectId: string, assetId: string) {
  const client = useApiClient();
  const queries = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      unwrap(
        await client.DELETE("/projects/{project_id}/assets/{asset_id}/depth", {
          params: { path: { project_id: projectId, asset_id: assetId } },
        }),
        checkClearAssetDepth,
      ),
    onSuccess: () => queries.invalidateQueries({ queryKey: depthKeys.all(projectId, assetId) }),
  });
}
