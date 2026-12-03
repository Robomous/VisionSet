/**
 * Which models the suggest bar's list offers, and why the rest are not there.
 *
 * ## Only what a click or Detect all can actually ask
 *
 * The list is a chooser, not an inventory: a row a person picks has to answer
 * when they click. So a connection is listed only when the wire says three
 * things of it — it is **ready** (`setup_state`), it answers a question the
 * editor asks (`point_suggest` for a click, `text_detect` for Detect all, read
 * off `capabilities`), and it **draws a shape the held class holds**
 * (`produces`). Nothing here works any of that out from a model id; every fact
 * is the server's, which is `ui-capabilities`' rule.
 *
 * Everything else is counted, by reason, so the list can say *N not listed* and
 * its ⓘ can say why — and the Models page is one press away for the ones
 * somebody wants to set up. Hiding them silently would leave a person hunting
 * for a model they know they installed.
 */

import type { SuggestibleGeometryType } from "@visionset/annotator";

import {
  DETECT_CAPABILITY,
  SUGGEST_CAPABILITY,
  drawsAny,
  type Connection,
} from "../data/inferenceQueries";
import { DEVICE_LABEL } from "../screens/inferenceCatalog";
import { bytes, kindLabel } from "../screens/modelCopy";

/** The bar's list: what a click can ask, what Detect all can ask, and the rest by reason. */
export interface SuggestModels {
  /** Ready, answers a click, draws a shape the class holds — in the list's own order. */
  readonly outline: readonly Connection[];
  /** Ready, answers a class name, draws a shape the class holds. */
  readonly detect: readonly Connection[];
  readonly hidden: HiddenModels;
}

export interface HiddenModels {
  /** Configured, but their weights are not here. */
  readonly notSetUp: number;
  /** Ready, and answering neither a click nor a class name. */
  readonly notAskable: number;
  /** Ready and askable, but drawing nothing the class can hold. */
  readonly wrongShape: readonly Connection[];
}

const NOTHING_HIDDEN: HiddenModels = { notSetUp: 0, notAskable: 0, wrongShape: [] };

/**
 * The listing for a class that holds `kinds`.
 *
 * `kinds` empty means the class is not known yet (or the tool is parked): then
 * nothing is filtered on shape, because narrowing to nothing would empty a list
 * that is about to be right.
 */
export function suggestModels(
  connections: readonly Connection[] | undefined,
  kinds: readonly SuggestibleGeometryType[],
): SuggestModels {
  if (connections === undefined) return { outline: [], detect: [], hidden: NOTHING_HIDDEN };
  const ready = connections.filter((row) => row.setup_state === "ready");
  const asks = (row: Connection): boolean =>
    row.capabilities.includes(SUGGEST_CAPABILITY) || row.capabilities.includes(DETECT_CAPABILITY);
  const askable = ready.filter(asks);
  const fits = (row: Connection): boolean => kinds.length === 0 || drawsAny(row, kinds);
  return {
    outline: askable.filter((row) => row.capabilities.includes(SUGGEST_CAPABILITY) && fits(row)),
    detect: askable.filter((row) => row.capabilities.includes(DETECT_CAPABILITY) && fits(row)),
    hidden: {
      notSetUp: connections.length - ready.length,
      notAskable: ready.length - askable.length,
      wrongShape: askable.filter((row) => !fits(row)),
    },
  };
}

export function hiddenCount(hidden: HiddenModels): number {
  return hidden.notSetUp + hidden.notAskable + hidden.wrongShape.length;
}

const SHAPE_PLURAL: Readonly<Record<string, string>> = {
  bbox: "boxes",
  obb: "rotated boxes",
  polygon: "polygons",
  polyline: "polylines",
  keypoints: "keypoints",
  cuboid_3d: "3D boxes",
  tag: "tags",
};

/** Why each of the rest is not listed, a sentence per reason — the count's ⓘ. */
export function hiddenLines(hidden: HiddenModels, className: string | null): readonly string[] {
  const lines: string[] = [];
  const { notSetUp, notAskable, wrongShape } = hidden;
  if (notSetUp > 0) {
    lines.push(
      notSetUp === 1
        ? "1 isn't set up yet: its weights are not on this machine."
        : `${notSetUp} aren't set up yet: their weights are not on this machine.`,
    );
  }
  if (notAskable > 0) {
    lines.push(
      `${notAskable} ${notAskable === 1 ? "answers" : "answer"} a question the editor can't ask — not a click, not a class name.`,
    );
  }
  if (wrongShape.length > 0) {
    const shapes = [...new Set(wrongShape.flatMap((row) => row.produces))].map((kind) => SHAPE_PLURAL[kind] ?? kind);
    const subject = className === null ? "this class" : `“${className}”`;
    lines.push(
      `${wrongShape.length} only ${wrongShape.length === 1 ? "draws" : "draw"} ${shapes.join(" and ")}, which ${subject} can't hold.`,
    );
  }
  return lines;
}

/** A device as people say it: `Apple GPU`, `CPU`; a device outside the list reads as itself. */
export function deviceLabel(device: string | null): string | null {
  if (device === null || device === "") return null;
  return Object.hasOwn(DEVICE_LABEL, device) ? DEVICE_LABEL[device as keyof typeof DEVICE_LABEL] : device;
}

/** The option's one differentiating fact: the device it runs on, or how it is reached. */
export function whereItRuns(connection: Connection): string {
  if (connection.connection_type === "local") return deviceLabel(connection.device) ?? kindLabel("local");
  return kindLabel(connection.connection_type);
}

function hostOf(url: string | null): string | null {
  if (url === null || url === "") return null;
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

/**
 * Where and how it runs, in a line: `fp32 · Apple GPU · 647.1 MB`, `HTTP ·
 * models.example.com`. The size only where the wire knows it — the last
 * download's total — and never guessed.
 */
export function runsLine(connection: Connection): string {
  if (connection.connection_type !== "local") {
    return [kindLabel(connection.connection_type), hostOf(connection.endpoint_url)].filter(Boolean).join(" · ");
  }
  const size = connection.download?.bytes_total;
  return [connection.precision, deviceLabel(connection.device), size == null ? null : bytes(size)]
    .filter((part): part is string => part !== null && part !== undefined && part !== "")
    .join(" · ");
}

/** A 40-character commit reads as its first seven; a tag or a branch as itself. */
export function shortRevision(revision: string): string {
  return /^[0-9a-f]{40}$/.test(revision) ? revision.slice(0, 7) : revision;
}
