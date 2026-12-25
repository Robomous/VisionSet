/**
 * The consequence pane: what the recipe does to one training image of the
 * release, and what an export of the release writes through it.
 *
 * The counts are the server's (`POST /releases/{id}/recipe-assessment`, read
 * in `assessment.ts`): the files the export for the judged model writes, by
 * fold, or the refusal it would answer with. They need a model — the draft's,
 * else the one the export has chosen — because what a format writes is the
 * format's to say. The picture is one asset of the project, rendered through
 * the recipe alone; the counts are the export, after its format narrows it.
 *
 * The picture is the server's own render (`POST /preprocessing-preview`) of
 * the release's first training asset, asked for once the draft has been still
 * for a moment. It is optional: with no release, no split, no spec that can
 * be sent yet, or a render the server refused, the pane draws the fit instead
 * (`ArtStage`), says the refusal quietly, and nothing about saving changes.
 */

import { useState, type JSX } from "react";

import { cn, Skeleton, ToggleGroup, ToggleGroupItem } from "@robomous/ui-core";
import { REFUSAL_PROSE, refusalProse } from "../../../data/refusals";
import { formatCount } from "../../../lib/format";
import { usePreprocessingPreview, useReleaseAssignment, type BalanceReport, type PreprocessingPreview, type RecipeAssessment, type Release } from "../../queries";
import type { ResizeChoice } from "../../recipeDraft";
import { DescriptionList, DescriptionRow } from "../../../patterns/DataDisplay";
import { NativeTable, TABLE_BAND, TABLE_CELL, TABLE_HEAD, TABLE_ROW } from "../../../patterns/NativeTable";
import { ArtStage, FitArt } from "./art";
import { SETTLE_MS, useSettled, type Assessments } from "./assessment";
import type { RecipeFlow } from "./flow";
import { FITS, opWords, wholePx } from "./words";

export function ConsequencePane({
  projectId,
  release,
  flow,
  peek,
  assessments,
}: {
  readonly projectId: string;
  readonly release: Release | undefined;
  readonly flow: RecipeFlow;
  readonly peek: ResizeChoice | null;
  readonly assessments: Assessments;
}): JSX.Element {
  const split = release !== undefined && release.split !== null;
  const assignment = useReleaseAssignment(split ? release.id : undefined);
  const variants = flow.draft.augments.length > 0 ? Number(flow.draft.variants) || 0 : 0;
  const model = assessments.target === undefined ? undefined : (flow.targets.find((one) => one.name === assessments.target)?.label ?? assessments.target);
  return (
    <aside
      aria-label="What the recipe makes"
      className="flex min-w-0 flex-col gap-4 border-t border-border/70 bg-muted/40 p-4 @min-[40rem]:overflow-y-auto @min-[40rem]:border-t-0 @min-[40rem]:border-s"
      data-testid="recipe-consequence"
    >
      <Preview projectId={projectId} assetIds={assignment.data?.train.slice(0, SAMPLES)} flow={flow} variants={variants} peek={peek} refused={assessments.draft.data?.refusal != null} target={assessments.target} />
      {release !== undefined && <Counts tag={release.tag} model={model} assessments={assessments} />}
    </aside>
  );
}

function Preview({
  projectId,
  assetIds,
  flow,
  variants,
  peek,
  refused,
  target,
}: {
  readonly projectId: string;
  readonly assetIds: readonly string[] | undefined;
  readonly flow: RecipeFlow;
  readonly variants: number;
  readonly peek: ResizeChoice | null;
  readonly refused: boolean;
  readonly target: string | undefined;
}): JSX.Element {
  const [chosen, setChosen] = useState(0);
  const [sample, setSample] = useState(0);
  const [illustrative, setIllustrative] = useState(false);
  const shown = Math.min(chosen, variants);
  const samples = assetIds?.length ?? 0;
  const assetId = assetIds?.[Math.min(sample, Math.max(samples - 1, 0))];
  const showcase = illustrative && shown > 0;
  const specKey = useSettled(JSON.stringify(flow.spec), SETTLE_MS);
  const spec = JSON.parse(specKey) as RecipeFlow["spec"];
  const preview = usePreprocessingPreview(projectId, assetId, shown, spec, specKey, showcase, target ?? null);
  const picture = assetId !== undefined && !preview.isError ? preview.data : undefined;
  const stale = preview.isPlaceholderData || specKey !== JSON.stringify(flow.spec);
  return (
    <section aria-label="Preview" className="flex flex-col gap-2" data-testid="recipe-preview">
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">Preview</h3>
      {samples > 1 && (
        <ToggleGroup
          type="single"
          size="sm"
          spacing={0.5}
          value={String(Math.min(sample, samples - 1))}
          onValueChange={(next) => next !== "" && setSample(Number(next))}
          aria-label="Training image to preview"
          className="flex-wrap"
          data-testid="recipe-preview-samples"
        >
          {Array.from({ length: samples }, (_, index) => (
            <ToggleGroupItem key={index} value={String(index)} className="text-xs" data-testid={`recipe-preview-sample-${index}`}>
              {`Image ${index + 1}`}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      )}
      {variants > 0 && (
        <ToggleGroup
          type="single"
          size="sm"
          spacing={0.5}
          value={String(shown)}
          onValueChange={(next) => next !== "" && setChosen(Number(next))}
          aria-label="Shown"
          className="flex-wrap"
          data-testid="recipe-preview-tabs"
        >
          {previewTabs(variants).map((tab) => (
            <ToggleGroupItem key={tab.name} value={String(tab.index)} className="text-xs" data-testid={`recipe-preview-${tab.index}`}>
              {tab.name}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      )}
      {picture === undefined ? (
        <Drawn flow={flow} peek={peek} />
      ) : (
        <Picture picture={picture} label={shown === 0 ? "the original" : `variant ${shown}`} stale={stale} />
      )}
      {shown > 0 && (
        <ToggleGroup
          type="single"
          size="sm"
          spacing={0.5}
          value={illustrative ? "showcase" : "actual"}
          onValueChange={(next) => next !== "" && setIllustrative(next === "showcase")}
          aria-label="Draw"
          data-testid="recipe-preview-mode"
        >
          <ToggleGroupItem value="actual" className="text-xs" data-testid="recipe-preview-mode-actual">
            As exported
          </ToggleGroupItem>
          <ToggleGroupItem value="showcase" className="text-xs" data-testid="recipe-preview-mode-showcase">
            Full strength
          </ToggleGroupItem>
        </ToggleGroup>
      )}
      {picture !== undefined && <Account picture={picture} refused={refused} stale={stale} />}
      {preview.isError && (
        <p className="text-pretty text-muted-foreground" data-testid="recipe-preview-error">
          {refusalProse(preview.error)}
        </p>
      )}
    </section>
  );
}

const SAMPLES = 4;

const short = (hash: string): string => hash.slice(0, 8);

function humanise(name: string): string {
  return name.replace(/[._]/g, " ");
}

function plainValue(value: boolean | number | string): string {
  return typeof value === "number" ? String(Number(value.toFixed(3))) : String(value);
}

const LOSS_VERBS = { cut: "cut away", clipped: "cut down", hidden: "hidden", hazed: "hazed" } as const;

function lossVerb(loss: PreprocessingPreview["losses"][number]): string {
  if (loss.step === "coarse_dropout") return LOSS_VERBS.hidden;
  if (loss.step === "fog") return LOSS_VERBS.hazed;
  return loss.dropped ? LOSS_VERBS.cut : LOSS_VERBS.clipped;
}

function Account({ picture, refused, stale }: { readonly picture: PreprocessingPreview; readonly refused: boolean; readonly stale: boolean }): JSX.Element {
  return (
    <div className={cn("flex flex-col gap-2 text-xs transition-opacity duration-150 motion-reduce:transition-none", stale && "opacity-60")} data-testid="recipe-preview-account">
      <Caption picture={picture} />
      <Downsampled picture={picture} />
      <Draws picture={picture} />
      <Losses picture={picture} />
      {picture.variant > 0 && !picture.showcase && (
        <p className="tabular-nums text-muted-foreground" data-testid="recipe-preview-key">
          recipe {short(picture.recipe_hash)} · image {short(picture.content_hash)} · variant {picture.variant}
        </p>
      )}
      {refused && (
        <p className="text-pretty text-muted-foreground" data-testid="recipe-preview-refused">
          The export for this model would refuse this recipe. The picture shows what the steps do, not what an export writes.
        </p>
      )}
    </div>
  );
}

function captionOf(picture: PreprocessingPreview): string {
  if (picture.variant === 0) return "The original, as the export writes it.";
  if (picture.showcase) return "Illustrative: every step at its full strength. No export writes this image.";
  return `Variant ${picture.variant} of this image, drawn exactly as the export draws it.`;
}

function Caption({ picture }: { readonly picture: PreprocessingPreview }): JSX.Element {
  return (
    <p className="text-pretty text-muted-foreground" data-testid="recipe-preview-caption">
      {captionOf(picture)}
    </p>
  );
}

function Downsampled({ picture }: { readonly picture: PreprocessingPreview }): JSX.Element | null {
  const { width, height, export_width: exportWidth, export_height: exportHeight } = picture;
  if (!picture.downsampled || width === null || height === null || exportWidth === null || exportHeight === null) return null;
  return (
    <p className="text-pretty text-muted-foreground" data-testid="recipe-preview-downsampled">
      Shown at {width}×{height}; the export writes {exportWidth}×{exportHeight}.
    </p>
  );
}

function Draws({ picture }: { readonly picture: PreprocessingPreview }): JSX.Element | null {
  if (picture.draws.length === 0) return null;
  return (
    <DescriptionList title={picture.showcase ? "Full-strength settings" : "Sampled for this variant"} data-testid="recipe-preview-draws">
      {picture.draws.map((draw, index) => (
        <DescriptionRow key={draw.op} term={opWords(draw.op, undefined).label} data-testid={`recipe-preview-draw-${index}`}>
          {Object.entries(draw.values)
            .map(([name, value]) => `${humanise(name)} ${plainValue(value)}`)
            .join(" · ") || "no parameters"}
        </DescriptionRow>
      ))}
    </DescriptionList>
  );
}

function Losses({ picture }: { readonly picture: PreprocessingPreview }): JSX.Element | null {
  if (picture.losses.length === 0) return null;
  const affected = new Set(picture.losses.map((loss) => loss.annotation_id)).size;
  return (
    <div className="flex flex-col gap-1" data-testid="recipe-preview-losses">
      <p className="font-medium">
        {affected} {affected === 1 ? "label" : "labels"} affected on this image
      </p>
      <ul className="flex flex-col gap-0.5 text-muted-foreground">
        {picture.losses.map((loss) => (
          <li key={`${loss.annotation_id}-${loss.step}`} data-testid="recipe-preview-loss">
            {loss.label_class}: {lossVerb(loss)} by {loss.step === "resize" ? "the resize" : opWords(loss.step, undefined).label}
          </li>
        ))}
      </ul>
    </div>
  );
}

function previewTabs(variants: number): readonly { readonly index: number; readonly name: string }[] {
  return Array.from({ length: variants + 1 }, (_, index) => ({ index, name: index === 0 ? "Original" : `Variant ${index}` }));
}

/** What the fit does, drawn: the option pointed at, else the one chosen, captioned with its line. */
function Drawn({ flow, peek }: { readonly flow: RecipeFlow; readonly peek: ResizeChoice | null }): JSX.Element {
  const drawn = peek ?? flow.draft.strategy;
  return (
    <ArtStage caption={FITS.find((one) => one.value === drawn)?.detail ?? ""}>
      <FitArt fit={drawn} width={wholePx(flow.draft.width)} height={wholePx(flow.draft.height)} className="h-28" />
    </ArtStage>
  );
}

function Picture({ picture, label, stale }: { readonly picture: PreprocessingPreview; readonly label: string; readonly stale: boolean }): JSX.Element {
  const width = picture.width ?? 1;
  const height = picture.height ?? 1;
  return (
    <div className="relative overflow-hidden rounded-lg bg-stage" data-testid="recipe-preview-image">
      <img
        src={`data:${picture.media_type};base64,${picture.image_base64}`}
        alt={`A training asset of the release through the recipe: ${label}`}
        className={cn("block h-auto w-full transition-opacity duration-150 motion-reduce:transition-none", stale && "opacity-60")}
      />
      <svg aria-hidden="true" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" className="pointer-events-none absolute inset-0 size-full">
        {picture.annotations.map((one) =>
          one.geometry.type === "bbox" ? (
            <rect
              key={one.id}
              x={one.geometry.x}
              y={one.geometry.y}
              width={one.geometry.width}
              height={one.geometry.height}
              className="fill-info/15 stroke-info"
              strokeWidth={1.5}
              vectorEffect="non-scaling-stroke"
            />
          ) : null,
        )}
      </svg>
    </div>
  );
}

function Row({ label, value, note, testId, strong = false }: { readonly label: string; readonly value: string; readonly note?: string; readonly testId: string; readonly strong?: boolean }): JSX.Element {
  return (
    <div className={cn("flex items-baseline justify-between gap-2", strong && "border-t border-border/70 pt-2 text-sm font-semibold")} data-testid={testId}>
      <dt className={cn(!strong && "text-muted-foreground")}>{label}</dt>
      <dd className="tabular-nums">
        {value}
        {note !== undefined && <span className="ms-1 font-normal text-muted-foreground">· {note}</span>}
      </dd>
    </div>
  );
}

function Counts({ tag, model, assessments }: { readonly tag: string; readonly model: string | undefined; readonly assessments: Assessments }): JSX.Element {
  const { draft, stale } = assessments;
  return (
    <section aria-label={`Images for ${tag}`} className="flex flex-col gap-2" data-testid="recipe-tally">
      <h3 className="truncate text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        For {tag}
        {model !== undefined && <span className="font-normal normal-case"> · {model}</span>}
      </h3>
      {model === undefined ? (
        <p className="text-pretty text-muted-foreground" data-testid="recipe-tally-no-model">
          Choose a model, here or in the export, to count what its export of {tag} writes.
        </p>
      ) : draft.isError ? (
        <p className="text-pretty text-muted-foreground" data-testid="recipe-tally-error">
          {refusalProse(draft.error)}
        </p>
      ) : draft.data === undefined ? (
        <div className="flex flex-col gap-1.5">
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-full" />
          <Skeleton className="h-4 w-2/3" />
        </div>
      ) : (
        <div className={cn("transition-opacity duration-150 motion-reduce:transition-none", stale && "opacity-60")} data-stale={stale || undefined}>
          <Answer assessment={draft.data} />
          {draft.data.balance !== null && <Distribution report={draft.data.balance} />}
        </div>
      )}
    </section>
  );
}

function Answer({ assessment }: { readonly assessment: RecipeAssessment }): JSX.Element {
  const { counts, refusal } = assessment;
  if (refusal !== null || counts === null) {
    return (
      <p className="text-pretty" data-testid="recipe-tally-refused">
        {refusal === null ? "" : (REFUSAL_PROSE[refusal.code] ?? refusal.message)}
      </p>
    );
  }
  const written = counts.source_files + counts.augmented_files;
  const added = counts.augmented_files;
  const unchanged = added > 0 ? "unchanged" : undefined;
  return (
    <dl className="flex flex-col gap-1.5">
      {counts.train_images === null || counts.val_images === null || counts.test_images === null ? (
        <Row label="Images written" value={formatCount(written)} note="no split" testId="recipe-tally-written" strong />
      ) : (
        <>
          <Row label="Training" value={formatCount(counts.train_images - added)} testId="recipe-tally-train" />
          {added > 0 && <Row label="Variants added" value={`+${formatCount(added)}`} testId="recipe-tally-added" />}
          <Row label="Validation" value={formatCount(counts.val_images)} note={unchanged} testId="recipe-tally-val" />
          <Row label="Test" value={formatCount(counts.test_images)} note={unchanged} testId="recipe-tally-test" />
          <Row label="Images written" value={formatCount(written)} testId="recipe-tally-written" strong />
        </>
      )}
      {counts.dropped_labels > 0 && <Row label="Labels dropped" value={formatCount(counts.dropped_labels)} note="cut away" testId="recipe-tally-dropped" />}
      {counts.clipped_labels > 0 && <Row label="Labels clipped" value={formatCount(counts.clipped_labels)} testId="recipe-tally-clipped" />}
      {counts.augment_dropped_labels > 0 && (
        <Row label="Variant labels dropped" value={formatCount(counts.augment_dropped_labels)} note="cut away" testId="recipe-tally-augment-dropped" />
      )}
      {counts.augment_clipped_labels > 0 && (
        <Row label="Variant labels clipped" value={formatCount(counts.augment_clipped_labels)} testId="recipe-tally-augment-clipped" />
      )}
    </dl>
  );
}

/** What a balance plans, per class: the train fold's labels before and after, and the target. */
function Distribution({ report }: { readonly report: BalanceReport }): JSX.Element {
  return (
    <div className="mt-3 flex flex-col gap-1.5" data-testid="recipe-balance-report">
      <p className="text-pretty" data-testid="recipe-balance-summary">
        {formatCount(report.variants)} {report.variants === 1 ? "variant" : "variants"} for {formatCount(report.images)} train {report.images === 1 ? "image" : "images"}
      </p>
      <NativeTable aria-label="Train labels per class">
        <thead className={TABLE_BAND}>
          <tr>
            <th scope="col" className={cn(TABLE_HEAD, "px-1.5 first:ps-2")}>Class</th>
            <th scope="col" className={cn(TABLE_HEAD, "px-1.5 text-end")}>Before</th>
            <th scope="col" className={cn(TABLE_HEAD, "px-1.5 text-end")}>After</th>
            <th scope="col" className={cn(TABLE_HEAD, "px-1.5 text-end last:pe-2")}>Target</th>
          </tr>
        </thead>
        <tbody>
          {report.classes.map((one) => {
            const note = classNote(one);
            return (
              <tr key={one.label_class} className={TABLE_ROW} data-testid={`recipe-balance-class-${one.label_class}`}>
                <td className={cn(TABLE_CELL, "w-full max-w-0 truncate px-1.5 first:ps-2")} title={one.label_class}>
                  {one.label_class}
                  {note !== undefined && (
                    <span className="block text-pretty whitespace-normal text-muted-foreground" data-testid={`recipe-balance-note-${one.label_class}`}>
                      {note}
                    </span>
                  )}
                </td>
                <td className={cn(TABLE_CELL, "px-1.5 text-end tabular-nums")}>{formatCount(one.before)}</td>
                <td className={cn(TABLE_CELL, "px-1.5 text-end tabular-nums")}>{formatCount(one.after)}</td>
                <td className={cn(TABLE_CELL, "px-1.5 text-end tabular-nums last:pe-2")}>{one.target === null ? "–" : formatCount(one.target)}</td>
              </tr>
            );
          })}
        </tbody>
      </NativeTable>
    </div>
  );
}

function classNote(one: BalanceReport["classes"][number]): string | undefined {
  if (one.target === null) return undefined;
  if (one.before === 0) return "no train label to copy";
  return one.after < one.target ? "below target" : undefined;
}
