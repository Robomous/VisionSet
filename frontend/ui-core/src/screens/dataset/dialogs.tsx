/**
 * The Dataset section's two dialogs, carried over as they were: taking an
 * asset out of the trunk, and publishing a release.
 */

import { Upload } from "lucide-react";
import { useState, type FormEvent, type JSX } from "react";

import { asApiError } from "../../data/errors";
import { formatCount } from "../../lib/format";
import { assetNoun } from "../../lib/assetNoun";
import { Alert, AlertDescription, AlertTitle, Button, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle, FieldDescription, FieldError, Input, Label } from "@robomous/ui-core";
import { classBlockers, describeClassCount, describeSequenceSplit, refusalProse, sequenceSplitRefusal, unreviewedWork, type UnreviewedWork } from "../../data/refusals";
import { focusQuietly } from "../../patterns/iconFocus";
import { trunkAssetLabel } from "../datasetAsset";
import { usePublishRelease, useRemoveDatasetAsset, type DatasetAsset, type DatasetStats } from "../queries";
import { KEEP_NOTHING, groupingOf, keepingIsComplete, type Keeping } from "./keepTogether";
import { KeepTogetherField } from "./KeepTogetherField";

/** The 409 that names classes: the active schema no longer describes some of the trunk. */
const CONTENT_VIOLATES_SCHEMA = "RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA";

/** The 409 consent answers: open batches hold saved work nobody has reviewed. */
const HAS_UNREVIEWED_WORK = "RELEASE_HAS_UNREVIEWED_WORK";

/** The 409 a split by sequence gets when it cannot fill its folds. */
const SEQUENCE_SPLIT_REFUSED = "SEQUENCE_SPLIT_REFUSED";

/**
 * Curation, and a confirmation that says what it actually costs.
 *
 * `DESIGN.md`: a confirmation names what will happen. Here the useful half of
 * that is mostly what will **not** happen, and every clause below was read off
 * `DatasetService.remove_asset` rather than assumed:
 *
 * - the asset, its annotations and its bytes all stay — content is hash-addressed
 *   and shared, so no dataset can know it is the last owner, and `BlobStore` has
 *   no `delete` at all;
 * - **a release that already names the asset is untouched**, because a release is
 *   a snapshot and curating the trunk afterwards does not reach back into it;
 * - promotion is a *union* with no memory of removals, so re-promoting the batch
 *   the asset came from puts it back.
 *
 * Which is exactly why the kernel gives this no `confirm=` gate — it is one of
 * only two service methods without one. The dialog is here because taking an
 * asset out of a release-bound dataset is still a decision, not because the
 * kernel demands consent for it, and the copy has to be honest about that
 * difference or it teaches the wrong thing about what removal means.
 */
export function RemoveAssetDialog({
  datasetId,
  asset,
  returnFocus,
  onClose,
  onRemoved,
}: {
  readonly datasetId: string;
  readonly asset: Pick<DatasetAsset, "id" | "modality" | "frame_index" | "content_hash">;
  /** Where the focus goes as it closes: its opener, or what stands after a removal took that away. */
  readonly returnFocus: () => HTMLElement | null;
  readonly onClose: () => void;
  readonly onRemoved: () => void;
}): JSX.Element {
  const remove = useRemoveDatasetAsset(datasetId);
  const noun = assetNoun(asset.modality, 1, "image");

  return (
    <Dialog open onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        data-testid="remove-asset-dialog"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          const back = returnFocus();
          if (back !== null) focusQuietly(back);
        }}
      >
        <DialogTitle>Remove {trunkAssetLabel(asset)} from the dataset?</DialogTitle>
        <DialogDescription data-testid="remove-asset-consequence">
          This takes the {noun} out of the dataset. Nothing is deleted: the {noun}, its annotations
          and its stored data all stay in the project, and any release already published is
          unaffected. Promoting the batch again will put it back in the dataset.
        </DialogDescription>
        {remove.isError && (
          <FieldError data-testid="remove-asset-error">{refusalProse(remove.error)}</FieldError>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            data-testid="remove-asset-submit"
            disabled={remove.isPending}
            onClick={() =>
              remove.mutate(asset.id, {
                onSuccess: () => {
                  onRemoved();
                  onClose();
                },
              })
            }
          >
            {remove.isPending ? "Removing…" : "Remove from dataset"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}


function describeUnreviewed(work: UnreviewedWork): string {
  const batches = `${formatCount(work.batchTotal)} open ${work.batchTotal === 1 ? "batch" : "batches"}`;
  const assets = `${formatCount(work.assetTotal)} ${work.assetTotal === 1 ? "asset" : "assets"}`;
  const listed = work.batches.length < work.batchTotal ? ` (${formatCount(work.batches.length)} shown)` : "";
  return `${assets} in ${batches} ${work.assetTotal === 1 ? "has" : "have"} saved work that nobody has finished${listed}.`;
}

type Fractions = { readonly train: string; readonly val: string; readonly test: string };

function SplitFields({
  fractions,
  seed,
  sum,
  balanced,
  onFraction,
  onSeed,
}: {
  readonly fractions: Fractions;
  readonly seed: string;
  readonly sum: number;
  readonly balanced: boolean;
  readonly onFraction: (fold: keyof Fractions, value: string) => void;
  readonly onSeed: (value: string) => void;
}): JSX.Element {
  return (
    <div className="grid grid-cols-4 gap-2">
      {(["train", "val", "test"] as const).map((fold) => (
        <div key={fold} className="flex flex-col gap-1">
          <Label htmlFor={`fraction-${fold}`} className="text-xs">
            {fold}
          </Label>
          <Input
            id={`fraction-${fold}`}
            data-testid={`fraction-${fold}`}
            type="number"
            step="0.05"
            min="0"
            max="1"
            value={fractions[fold]}
            onChange={(event) => onFraction(fold, event.target.value)}
          />
        </div>
      ))}
      <div className="flex flex-col gap-1">
        <Label htmlFor="split-seed" className="text-xs">
          seed
        </Label>
        <Input
          id="split-seed"
          data-testid="split-seed"
          type="number"
          value={seed}
          onChange={(event) => onSeed(event.target.value)}
        />
      </div>
      <p className="col-span-4 text-xs text-muted-foreground" data-testid="split-hint">
        {balanced
          ? "The split keys on each asset's content hash, so the same seed gives the same folds on every machine."
          : `Fractions must sum to 1 — they sum to ${sum.toFixed(2)}.`}
      </p>
    </div>
  );
}

function ConsentAlert({
  failure,
  unreviewed,
  consented,
  onConsented,
}: {
  readonly failure: ReturnType<typeof asApiError>;
  readonly unreviewed: UnreviewedWork | null;
  readonly consented: boolean;
  readonly onConsented: (consented: boolean) => void;
}): JSX.Element {
  return (
    <Alert variant="destructive" data-testid="publish-consent">
      <AlertTitle>Some work in this dataset has not been reviewed</AlertTitle>
      <AlertDescription>
        <p>{refusalProse(failure)}</p>
        {unreviewed !== null && (
          <>
            <p className="mt-2 text-sm" data-testid="publish-consent-summary">
              {describeUnreviewed(unreviewed)}
            </p>
            <ul className="mt-2 list-disc pl-5 text-sm" data-testid="publish-consent-batches">
              {unreviewed.batches.map((batch) => (
                <li key={batch.batch_id}>
                  {batch.batch_name}: {formatCount(batch.asset_count)} {batch.asset_count === 1 ? "asset" : "assets"}
                </li>
              ))}
            </ul>
          </>
        )}
        <label className="mt-2 flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="accent-primary"
            data-testid="publish-consent-checkbox"
            checked={consented}
            onChange={(event) => onConsented(event.target.checked)}
          />
          Publish anyway, freezing that work as it stands.
        </label>
      </AlertDescription>
    </Alert>
  );
}

function ClassBlockers({ blockers }: { readonly blockers: NonNullable<ReturnType<typeof classBlockers>> }): JSX.Element {
  return (
    <div className="flex flex-col gap-1 text-sm" data-testid="publish-blockers">
      <ul className="list-disc pl-5">
        {blockers.map((blocker) => (
          <li key={blocker.label_class}>{describeClassCount(blocker)}</li>
        ))}
      </ul>
      <p className="text-muted-foreground" data-testid="publish-remedy">
        Correct those labels in a new batch, remove the assets from the dataset, or
        publish a schema version that describes the classes again — then publish.
      </p>
    </div>
  );
}

function publishRequest({
  tag,
  consenting,
  split,
  fractions,
  seed,
  keeping,
}: {
  readonly tag: string;
  readonly consenting: boolean;
  readonly split: boolean;
  readonly fractions: Fractions;
  readonly seed: string;
  readonly keeping: Keeping;
}): Parameters<ReturnType<typeof usePublishRelease>["mutate"]>[0] {
  return {
    tag: tag.trim(),
    ...(consenting ? { allowUnreviewed: true } : {}),
    ...(split
      ? {
          split: {
            train: Number(fractions.train),
            val: Number(fractions.val),
            test: Number(fractions.test),
            seed: Number(seed),
            ...groupingOf(keeping),
          },
        }
      : {}),
  };
}

function PublishSubmit({ disabled, pending, needsConsent }: { readonly disabled: boolean; readonly pending: boolean; readonly needsConsent: boolean }): JSX.Element {
  return (
    <Button type="submit" variant="default" data-testid="publish-submit" disabled={disabled}>
      <Upload className="size-4" aria-hidden="true" />
      {pending ? "Publishing…" : needsConsent ? "Publish anyway" : "Publish"}
    </Button>
  );
}

/** Why the release was not published, and the consent that answers it where one does. */
function PublishRefusal({
  error,
  consented,
  onConsented,
}: {
  readonly error: unknown;
  readonly consented: boolean;
  readonly onConsented: (consented: boolean) => void;
}): JSX.Element {
  const failure = asApiError(error);
  if (failure.code === HAS_UNREVIEWED_WORK) {
    return <ConsentAlert failure={failure} unreviewed={unreviewedWork(failure.detail)} consented={consented} onConsented={onConsented} />;
  }
  const uncut = failure.code === SEQUENCE_SPLIT_REFUSED ? sequenceSplitRefusal(failure.detail) : null;
  const blockers = failure.code === CONTENT_VIOLATES_SCHEMA ? classBlockers(failure.detail) : null;
  return (
    <>
      <FieldError data-testid="publish-error">{refusalProse(error)}</FieldError>
      {uncut !== null && (
        <p className="text-sm" data-testid="publish-split-refusal">
          {describeSequenceSplit(uncut)}
        </p>
      )}
      {blockers !== null && <ClassBlockers blockers={blockers} />}
    </>
  );
}

export function PublishDialog({
  datasetId,
  stats,
  open,
  onClose,
}: {
  readonly datasetId: string;
  /** The dataset's counts, or undefined while they are unknown. */
  readonly stats: DatasetStats | undefined;
  readonly open: boolean;
  readonly onClose: () => void;
}): JSX.Element {
  const publish = usePublishRelease(datasetId);
  const [tag, setTag] = useState("");
  const [split, setSplit] = useState(false);
  const [fractions, setFractions] = useState({ train: "0.7", val: "0.15", test: "0.15" });
  const [seed, setSeed] = useState("0");
  const [keeping, setKeeping] = useState(KEEP_NOTHING);
  const [consented, setConsented] = useState(false);

  const sum = Number(fractions.train) + Number(fractions.val) + Number(fractions.test);
  // The kernel compares with `math.isclose(..., abs_tol=1e-9)` because
  // `0.7 + 0.15 + 0.15 != 1.0` in binary floating point. Mirrored rather than
  // restated: a stricter check here would refuse a recipe the API accepts.
  const balanced = Math.abs(sum - 1) < 1e-9;
  const needsConsent = publish.isError && asApiError(publish.error).code === HAS_UNREVIEWED_WORK;

  function close(): void {
    setConsented(false);
    publish.reset();
    onClose();
  }

  function submit(event: FormEvent): void {
    event.preventDefault();
    const consenting = needsConsent && consented;
    setConsented(false);
    publish.mutate(
      publishRequest({ tag, consenting, split, fractions, seed, keeping }),
      {
        onSuccess: () => {
          setTag("");
          close();
        },
      },
    );
  }

  return (
    <Dialog open={open} onOpenChange={(next) => !next && close()}>
      <DialogContent data-testid="publish-dialog">
        <DialogTitle>Publish a release</DialogTitle>
        <DialogDescription>
          Freezes the dataset as it is now. The manifest is a pure function of content, so
          publishing an unchanged dataset twice produces byte-identical documents.
        </DialogDescription>
        <form className="flex flex-col gap-3" onSubmit={submit}>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="release-tag">Tag</Label>
            <Input
              id="release-tag"
              data-testid="release-tag"
              value={tag}
              onChange={(event) => setTag(event.target.value)}
              placeholder="v1"
              autoFocus
            />
            {/* The opposite of a project name, which is unique case-insensitively.
                Two rules, each beside its own index. */}
            <FieldDescription>Unique per dataset, and case-sensitive.</FieldDescription>
          </div>

          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="accent-primary"
              data-testid="use-split"
              checked={split}
              onChange={(event) => setSplit(event.target.checked)}
            />
            Assign train / val / test folds
          </label>

          {split && (
            <SplitFields
              fractions={fractions}
              seed={seed}
              sum={sum}
              balanced={balanced}
              onFraction={(fold, value) => setFractions((current) => ({ ...current, [fold]: value }))}
              onSeed={setSeed}
            />
          )}
          {split && <KeepTogetherField keeping={keeping} stats={stats} onChange={setKeeping} />}

          {publish.isError && <PublishRefusal error={publish.error} consented={consented} onConsented={setConsented} />}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={close}>
              Cancel
            </Button>
            <PublishSubmit
              disabled={tag.trim() === "" || publish.isPending || (split && !(balanced && keepingIsComplete(keeping))) || (needsConsent && !consented)}
              pending={publish.isPending}
              needsConsent={needsConsent}
            />
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

