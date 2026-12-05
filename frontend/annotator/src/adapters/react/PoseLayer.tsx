/**
 * The image's poses, drawn from the host's pose document above the scene.
 *
 * The marks are `KeypointLayer`'s: a visible joint is a dot in its class colour
 * ringed in white, an occluded one a hollow dot with a dashed ring, an
 * unlabeled one is not drawn, and skeleton edges join drawn joints. On top of
 * that the selected person's edges are heavier, and the selected joint wears a
 * wider ring and its name, so which joint the keyboard moves is never a guess.
 *
 * Inert: the pane hit-tests in core (`topmostJointAt`) and nothing here takes
 * a pointer. The store's rendered document is drawn, so a drag shows live.
 */

import { useMemo, type JSX } from "react";

import { keypointLabels } from "../../core/geometry/keypoints";
import { posesInOrder, type PoseDocument } from "../../core/pose/poseDocument";
import type { AnnotatorStore } from "../../core/state/store";
import type { Point } from "../../core/types";
import { useAnnotatorSnapshot } from "./hooks";
import { KEYPOINT_PX } from "./KeypointLayer";
import { classColor, screenPx } from "./paint";
import { STROKE_PX, occludedDash } from "./Shapes";

const RING_PX = 1.5;
const OCCLUDED_RING_PX = 2;
const OCCLUDED_RING_DASHES = 12;
const SELECTED_EDGE_PX = STROKE_PX * 1.75;
const SELECTED_JOINT_RING_PX = KEYPOINT_PX + 4;
const NAME_FONT_PX = 12;

export interface PoseLayerProps {
  readonly store: AnnotatorStore<PoseDocument>;
  readonly selected: { readonly id: string; readonly slot: number | null } | null;
  readonly hiddenIds?: ReadonlySet<string> | undefined;
  readonly zoom: number;
  /** A word beside the pointer, such as the next joint to place, or `null`. */
  readonly hint?: { readonly at: Point; readonly text: string } | null;
}

export function PoseLayer({ store, selected, hiddenIds, zoom, hint = null }: PoseLayerProps): JSX.Element | null {
  const snapshot = useAnnotatorSnapshot(store);
  const document = snapshot.rendered;
  const classes = document.schema.classes;
  const labels = useMemo(() => {
    const shown = posesInOrder(document).filter((one) => hiddenIds?.has(one.id) !== true);
    return keypointLabels(shown, classes);
  }, [document, classes, hiddenIds]);
  if (labels.length === 0 && hint === null) return null;

  const declared = new Map(classes.map((one) => [one.name, one]));
  const radius = screenPx(KEYPOINT_PX, zoom);
  const ring = screenPx(RING_PX, zoom);
  const occludedRing = screenPx(OCCLUDED_RING_PX, zoom);
  const dash = occludedDash(screenPx(1, zoom));
  const ringDash = String((2 * Math.PI * radius) / OCCLUDED_RING_DASHES);
  const font = screenPx(NAME_FONT_PX, zoom);

  return (
    <g data-testid="pose-layer" pointerEvents="none">
      {labels.map((label) => {
        const color = classColor(declared.get(label.labelClass), label.labelClass);
        const isSelected = selected?.id === label.id;
        const names = declared.get(label.labelClass)?.keypoints?.names ?? [];
        const edge = screenPx(isSelected ? SELECTED_EDGE_PX : STROKE_PX, zoom);
        const chosen = isSelected && selected.slot !== null ? label.points.find((point) => point.index === selected.slot) : undefined;
        return (
          <g
            key={label.id}
            data-pose-id={label.id}
            data-label-class={label.labelClass}
            data-selected={isSelected || undefined}
          >
            {label.edges.map((one, index) => (
              <line
                key={`edge-${index}`}
                data-keypoint-edge={index}
                data-occluded={one.occluded ? "true" : undefined}
                x1={one.from[0]}
                y1={one.from[1]}
                x2={one.to[0]}
                y2={one.to[1]}
                stroke={color}
                strokeWidth={edge}
                strokeLinecap="round"
                strokeDasharray={one.occluded ? dash : undefined}
              />
            ))}
            {label.points.map((point) => (
              <circle
                key={point.index}
                data-keypoint={point.index}
                data-joint-name={names[point.index]}
                data-occluded={point.occluded ? "true" : undefined}
                cx={point.at[0]}
                cy={point.at[1]}
                r={radius}
                fill={point.occluded ? "none" : color}
                stroke={point.occluded ? color : "#ffffff"}
                strokeWidth={point.occluded ? occludedRing : ring}
                strokeDasharray={point.occluded ? ringDash : undefined}
              />
            ))}
            {chosen !== undefined && (
              <g data-testid="pose-selected-joint" data-slot={chosen.index}>
                <circle
                  cx={chosen.at[0]}
                  cy={chosen.at[1]}
                  r={screenPx(SELECTED_JOINT_RING_PX, zoom)}
                  fill="none"
                  stroke="#ffffff"
                  strokeWidth={screenPx(2, zoom)}
                />
                <circle
                  cx={chosen.at[0]}
                  cy={chosen.at[1]}
                  r={screenPx(SELECTED_JOINT_RING_PX + 1.5, zoom)}
                  fill="none"
                  stroke={color}
                  strokeWidth={screenPx(1, zoom)}
                />
                <JointWord
                  at={chosen.at}
                  text={names[chosen.index] ?? `joint ${chosen.index + 1}`}
                  font={font}
                  offset={screenPx(SELECTED_JOINT_RING_PX + 4, zoom)}
                  stroke={screenPx(3, zoom)}
                />
              </g>
            )}
          </g>
        );
      })}
      {hint !== null && (
        <g data-testid="pose-hint">
          <JointWord at={hint.at} text={hint.text} font={font} offset={screenPx(14, zoom)} stroke={screenPx(3, zoom)} />
        </g>
      )}
    </g>
  );
}

/** A word in white with a dark halo beside a point, legible on any picture. */
function JointWord({
  at,
  text,
  font,
  offset,
  stroke,
}: {
  readonly at: Point;
  readonly text: string;
  readonly font: number;
  readonly offset: number;
  readonly stroke: number;
}): JSX.Element {
  return (
    <text
      x={at[0] + offset}
      y={at[1] - offset}
      fontSize={font}
      fontWeight={500}
      fill="#ffffff"
      stroke="rgba(0,0,0,0.7)"
      strokeWidth={stroke}
      paintOrder="stroke"
      style={{ fontFamily: "inherit" }}
    >
      {text}
    </text>
  );
}
