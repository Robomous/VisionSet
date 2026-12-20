import type { Offer } from "@visionset/ui-core";
import efficientSamTiManifest from "./manifests/efficient-sam-ti.json";

/**
 * One immutable model artifact, in the field names of the Python kernel's
 * `ArtifactManifest` (`visionset.kernel.domain.artifact`), which validates every
 * file under `manifests/` — see tests/inference/test_curated_admission.py.
 */
export interface ArtifactManifest {
  readonly model_id: string;
  readonly revision: string;
  readonly kind: "checkpoint" | "onnx";
  readonly source: { readonly repository: string; readonly revision: string };
  readonly files: readonly { readonly path: string; readonly size: number; readonly sha256: string }[];
  readonly adapter: { readonly name: string; readonly version: number };
  readonly offers: readonly { readonly task: string; readonly prompt: string }[];
  readonly runtimes: readonly string[];
  readonly constraints: Readonly<Record<string, number | boolean | string>>;
  readonly onnx: {
    readonly opset: number;
    readonly dtype: string;
    readonly execution_providers: readonly string[];
  } | null;
  readonly evidence: Readonly<
    Record<
      string,
      readonly {
        readonly verdict: "permitted" | "restricted" | "unknown";
        readonly revision: string;
        readonly license?: string;
      }[]
    >
  >;
  readonly curated: boolean;
}

export interface ArtifactAdmission {
  readonly role: "encoder" | "decoder";
  readonly path: string;
  readonly bytes: number;
  readonly sha256: string;
  readonly contentType: "application/octet-stream";
}

/** The browser execution providers; the manifest's wider vocabulary also names `cpu` and `cuda`. */
export type BrowserExecutionProvider = "webgpu" | "wasm";

export interface BrowserModelAdmission {
  readonly id: string;
  readonly label: string;
  readonly revision: string;
  /** The stable VisionSet provenance stamped on annotations accepted from this runtime. */
  readonly annotationModelRef: string;
  /** The identity spelling published by the remote registry and immutable manifest. */
  readonly registryModelRef: string;
  readonly manifestPath: string;
  readonly adapter: "efficient-sam-ti";
  /** Derived from the manifest's evidence by `licenseLabelOf`; names a weights licence only once its axis is permitted. */
  readonly license: string;
  readonly source: {
    readonly label: string;
    readonly repository: string;
    readonly revision: string;
  };
  readonly runtime: {
    readonly format: "onnx";
    readonly opset: number;
    readonly onnxruntimeWeb: string;
    /** The providers this artifact was verified on, each recorded separately in the manifest. */
    readonly executionProviders: readonly BrowserExecutionProvider[];
  };
  readonly capabilities: {
    readonly pointSuggest: true;
    readonly positivePoints: true;
    readonly negativePoints: false;
    readonly maxPoints: number;
  };
  /** What the manifest offers, each answered in this adapter's output shape. */
  readonly offers: readonly Offer[];
  /** The verdict over the manifest's recorded evidence. */
  readonly verdict: AdmissionVerdict;
  readonly artifacts: readonly [ArtifactAdmission, ArtifactAdmission];
}

export interface AdmissionVerdict {
  readonly state: "admitted" | "pending" | "denied";
  readonly reason: string | null;
}

export const EFFICIENT_SAM_TI_MANIFEST = efficientSamTiManifest as ArtifactManifest;

const SEVERITY = { permitted: 0, unknown: 1, restricted: 2 } as const;

/**
 * The kernel's `admission_verdict` over what the manifest records, with its reason
 * strings: each axis takes its strictest item, an empty axis is unknown, any
 * restricted axis denies and any unknown one leaves it pending. The kernel also
 * classifies each licence, which can only make a verdict stricter;
 * tests/inference/test_curated_admission.py holds the two equal for every manifest.
 */
export function verdictOf(manifest: ArtifactManifest): AdmissionVerdict {
  const axes = Object.entries(manifest.evidence).map(([axis, items]) => {
    const worst = items.reduce<keyof typeof SEVERITY>(
      (found, item) => (SEVERITY[item.verdict] > SEVERITY[found] ? item.verdict : found),
      items.length === 0 ? "unknown" : "permitted",
    );
    return [axis, worst] as const;
  });
  const restricted = axes.filter(([, verdict]) => verdict === "restricted").map(([axis]) => axis);
  if (restricted.length > 0) return { state: "denied", reason: `restricted: ${restricted.join(", ")}` };
  const unknown = axes.filter(([, verdict]) => verdict === "unknown").map(([axis]) => axis);
  if (unknown.length > 0) return { state: "pending", reason: `no permissive evidence for: ${unknown.join(", ")}` };
  return { state: "admitted", reason: null };
}

const NOT_ESTABLISHED = "not established";

function licensesOf(manifest: ArtifactManifest, axis: string): string {
  const items = manifest.evidence[axis] ?? [];
  const names = [...new Set(items.map((item) => item.license))];
  const established =
    items.length > 0 &&
    items.every((item) => item.verdict === "permitted" && (axis !== "weights_license" || item.revision === manifest.source.revision)) &&
    names.every((name) => name !== undefined);
  return established ? names.join(", ") : NOT_ESTABLISHED;
}

/**
 * What the evidence supports, weights first: a licence is named only where every item on its
 * axis is permitted and states one, and weights evidence only at the source revision, as the
 * kernel's `_item_verdict` reads it. The implementation's licence is never read as the weights'.
 */
export function licenseLabelOf(manifest: ArtifactManifest): string {
  return `weights: ${licensesOf(manifest, "weights_license")}; code: ${licensesOf(manifest, "implementation_license")}`;
}

function artifactOf(manifest: ArtifactManifest, role: ArtifactAdmission["role"], path: string): ArtifactAdmission {
  const file = manifest.files.find((candidate) => candidate.path === path);
  if (file === undefined) throw new Error(`${manifest.model_id} lists no ${path}`);
  return { role, path, bytes: file.size, sha256: file.sha256, contentType: "application/octet-stream" };
}

function opsetOf(manifest: ArtifactManifest): number {
  if (manifest.onnx === null) throw new Error(`${manifest.model_id} is not an ONNX artifact`);
  return manifest.onnx.opset;
}

function browserProvidersOf(manifest: ArtifactManifest): readonly BrowserExecutionProvider[] {
  if (manifest.onnx === null) throw new Error(`${manifest.model_id} is not an ONNX artifact`);
  const providers = manifest.onnx.execution_providers.filter(
    (provider): provider is BrowserExecutionProvider => provider === "webgpu" || provider === "wasm",
  );
  if (providers.length === 0) throw new Error(`${manifest.model_id} records no browser execution provider`);
  return providers;
}

function maxPointsOf(manifest: ArtifactManifest): number {
  const value = manifest.constraints["max_points"];
  if (typeof value !== "number") throw new Error(`${manifest.model_id} states no max_points`);
  return value;
}

/** Identity and integrity are read from the manifest, so they are stated exactly once. */
export const EFFICIENT_SAM_TI_ADMISSION: BrowserModelAdmission = Object.freeze({
  id: "efficient-sam-ti",
  label: "EfficientSAM-Ti",
  revision: EFFICIENT_SAM_TI_MANIFEST.revision,
  annotationModelRef: `efficient-sam-ti@${EFFICIENT_SAM_TI_MANIFEST.revision}`,
  registryModelRef: `${EFFICIENT_SAM_TI_MANIFEST.model_id}@${EFFICIENT_SAM_TI_MANIFEST.revision}`,
  manifestPath: `/models/efficient-sam-ti/${EFFICIENT_SAM_TI_MANIFEST.revision}/manifest.json`,
  adapter: "efficient-sam-ti",
  license: licenseLabelOf(EFFICIENT_SAM_TI_MANIFEST),
  source: {
    label: "EfficientSAM",
    repository: EFFICIENT_SAM_TI_MANIFEST.source.repository,
    revision: EFFICIENT_SAM_TI_MANIFEST.source.revision,
  },
  runtime: { format: "onnx", opset: opsetOf(EFFICIENT_SAM_TI_MANIFEST), onnxruntimeWeb: "1.29.0",
    executionProviders: browserProvidersOf(EFFICIENT_SAM_TI_MANIFEST),
  },
  capabilities: {
    pointSuggest: true,
    positivePoints: true,
    negativePoints: false,
    maxPoints: maxPointsOf(EFFICIENT_SAM_TI_MANIFEST),
  },
  offers: EFFICIENT_SAM_TI_MANIFEST.offers.map((offer) => ({ ...offer, produces: ["mask"], modality: "image" })),
  verdict: verdictOf(EFFICIENT_SAM_TI_MANIFEST),
  artifacts: [
    artifactOf(EFFICIENT_SAM_TI_MANIFEST, "encoder", "encoder.onnx"),
    artifactOf(EFFICIENT_SAM_TI_MANIFEST, "decoder", "decoder.onnx"),
  ] as const,
} satisfies BrowserModelAdmission);

/**
 * Whether any recorded evidence states a restriction, which denies the model.
 *
 * Only what is recorded: the full verdict also classifies each licence, and the
 * Python suite derives it for every manifest and refuses one that is denied. A
 * pending model stays offered, for an explicit download only.
 */
export function recordsARestriction(manifest: ArtifactManifest): boolean {
  return verdictOf(manifest).state === "denied";
}

export function offerable(
  entries: readonly { readonly admission: BrowserModelAdmission; readonly manifest: ArtifactManifest }[],
): readonly BrowserModelAdmission[] {
  return entries.filter(({ manifest }) => !recordsARestriction(manifest)).map(({ admission }) => admission);
}

export const OFFERED_BROWSER_MODELS: readonly BrowserModelAdmission[] = Object.freeze(
  offerable([{ admission: EFFICIENT_SAM_TI_ADMISSION, manifest: EFFICIENT_SAM_TI_MANIFEST }]),
);
