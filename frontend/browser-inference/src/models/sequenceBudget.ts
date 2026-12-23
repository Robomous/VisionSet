import { InferenceRuntimeError } from "../errors.js";
import { SAM21, stillNeeded } from "./sam21.js";
import {
  sequenceStepAt,
  sequenceStepCount,
  stepsObject,
  type SequenceLimits,
  type SequencePrompt,
  type SequenceRequest,
} from "./sequence.js";

/** What tracking one object through one frame leaves behind, as the loaded graphs answer it. */
export interface FrameMemoryBytes {
  readonly memory: number;
  readonly pointer: number;
}

const FLOAT = Float32Array.BYTES_PER_ELEMENT;

/** The size `encodeSeed` gives a prompt, without encoding it. */
function seedBytes(prompt: SequencePrompt): number {
  if (prompt.kind === "mask") return SAM21.imageSize ** 2 * FLOAT;
  const points = prompt.kind === "box" ? 2 : prompt.positive.length + prompt.negative.length;
  return points * 3 * FLOAT;
}

/**
 * The most a session holds after any of its steps, found by walking them with the rule that
 * decides what the worker releases, so a session is refused before its first frame.
 */
export function peakMemoryBytes(request: SequenceRequest, perFrame: FrameMemoryBytes): number {
  const { frameCount, seeds } = request;
  const seeded = seeds.reduce((bytes, { prompt }) => bytes + seedBytes(prompt), 0);
  const objects = seeds.map(({ frame }) => ({ frame, kept: [] as number[], bytes: 0 }));
  let peak = 0;
  for (let step = 0; step < sequenceStepCount(frameCount, seeds); step += 1) {
    const { frame, pass } = sequenceStepAt(step, frameCount, seeds);
    let held = 0;
    for (const object of objects) {
      if (stepsObject(object.frame, frame, pass)) {
        object.bytes = 0;
        object.kept = [...object.kept, frame].filter((kept) => {
          const needed = stillNeeded(kept, frame, pass, object.frame, frameCount);
          if (needed.memory) object.bytes += perFrame.memory;
          if (needed.pointer) object.bytes += perFrame.pointer;
          return needed.pointer;
        });
      }
      held += object.bytes;
    }
    peak = Math.max(peak, held);
  }
  return seeded + peak;
}

export function requireMemoryBudget(
  bytes: number,
  request: SequenceRequest,
  limits: SequenceLimits,
): void {
  if (bytes <= limits.maxMemoryBytes) return;
  throw new InferenceRuntimeError(
    "budget-exceeded",
    `Following ${request.seeds.length} object(s) through this sequence keeps up to ${bytes} bytes ` +
      `and maxMemoryBytes is ${limits.maxMemoryBytes}. Follow fewer objects at once, or raise ` +
      "maxMemoryBytes.",
  );
}
