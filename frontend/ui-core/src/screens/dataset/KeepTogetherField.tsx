/** The Publish dialog's *Keep together* choice, with the block size a sequence split needs. */

import { Input, Label } from "@robomous/ui-core";
import { useId, type JSX } from "react";

import { InfoTip } from "../../patterns/InfoTip";
import { Segmented, type SegmentOption } from "../../patterns/Segmented";
import { WarnTip } from "../../patterns/WarnTip";
import type { DatasetStats } from "../queries";
import { keepingIsComplete, keepingWarning, type Keeping, type KeepTogether } from "./keepTogether";

const CHOICES: readonly SegmentOption<KeepTogether>[] = [
  { value: "nothing", label: "Nothing", testId: "keep-nothing" },
  { value: "sequence", label: "Sequence", testId: "keep-sequence" },
  { value: "group_label", label: "Group label", testId: "keep-group_label" },
];

const MEANS: Record<KeepTogether, { readonly title: string; readonly body: string }> = {
  nothing: {
    title: "Each image on its own",
    body: "Images are placed at random, so neighbouring frames of a video or sequence can land in different folds.",
  },
  sequence: {
    title: "Blocks of neighbouring frames",
    body: "Videos and imported sequences are cut into blocks, and each block stays in one fold. Other images are placed on their own.",
  },
  group_label: {
    title: "Images with the same label",
    body: "Images that share the group label they were added with stay in one fold. Images without one are placed on their own.",
  },
};

export function KeepTogetherField({
  keeping,
  stats,
  onChange,
}: {
  readonly keeping: Keeping;
  /** The dataset's counts, or undefined while they are unknown. */
  readonly stats: DatasetStats | undefined;
  readonly onChange: (keeping: Keeping) => void;
}): JSX.Element {
  const sizeId = useId();
  const problemId = useId();
  const means = MEANS[keeping.together];
  const warning = keepingWarning(keeping.together, stats);
  const complete = keepingIsComplete(keeping);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <div className="flex items-center gap-1 text-xs">
          <span className="font-medium">Keep together</span>
          <InfoTip label="About keeping images together" title={means.title} describe testId="info-keep-together">
            {means.body}
          </InfoTip>
          {warning !== null && (
            <WarnTip title={warning.title} testId="split-warning">
              {warning.why}
            </WarnTip>
          )}
        </div>
        <Segmented<KeepTogether>
          label="Keep together"
          value={keeping.together}
          options={CHOICES}
          onChange={(together) => onChange({ ...keeping, together })}
          testId="keep-together"
        />
      </div>
      {keeping.together === "sequence" && (
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center gap-1 text-xs">
            <Label htmlFor={sizeId} className="text-xs">
              Frames per block
            </Label>
            <InfoTip label="About frames per block" title="Neighbours that stay together" describe testId="info-block-size">
              Each run of this many consecutive frames stays in one fold. Larger blocks part fewer neighbours, but fold sizes follow the fractions less closely.
            </InfoTip>
          </div>
          <Input
            id={sizeId}
            data-testid="split-block-size"
            type="number"
            min="1"
            step="1"
            required
            className="w-32"
            value={keeping.blockSize}
            aria-invalid={!complete && keeping.blockSize !== ""}
            aria-describedby={complete ? undefined : problemId}
            onChange={(event) => onChange({ ...keeping, blockSize: event.target.value })}
          />
          {!complete && (
            <p id={problemId} className="text-xs text-muted-foreground" data-testid="block-size-problem">
              To publish, enter how many frames each block holds: a whole number, 1 or more.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
