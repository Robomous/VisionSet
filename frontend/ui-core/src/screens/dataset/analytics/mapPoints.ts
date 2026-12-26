/**
 * The embedding map's geometry: where each projected vector is drawn, which one
 * a press or an arrow key reaches, and which occurrences a selection names. Pure,
 * and in the drawing's own units.
 */

import type { EmbeddingProjection, ProjectionPoint } from "../../analyticsQueries";
import { occurrenceKey, type GalleryOccurrence } from "./analyticsState";

export const MAP_WIDTH = 480;
export const MAP_HEIGHT = 360;
const PAD = 18;
/** Centres closer than this draw one mark over another. */
const OVERLAP = 4;

export interface Spot {
  readonly id: string;
  readonly point: ProjectionPoint;
  readonly x: number;
  readonly y: number;
}

export interface At {
  readonly x: number;
  readonly y: number;
}

export type Direction = "left" | "right" | "up" | "down";

export function pointId(point: ProjectionPoint): string {
  return `${occurrenceKey(point)}:${point.annotation_id ?? "-"}`;
}

/** What identifies a drawing: two reports that agree on it hold the same coordinates (`docs/content/quality.md`). */
export function drawingOf({ digest, parameters: p, runtime: r }: EmbeddingProjection): string {
  return JSON.stringify([digest, p.method, p.limit, p.k, p.seed, p.min_per_class, r.visionset, r.python, r.algorithm]);
}

/** Every point in the drawing's units, left to right. Both axes keep one scale, so the plane is not stretched. */
export function spotsOf(points: readonly ProjectionPoint[]): readonly Spot[] {
  if (points.length === 0) return [];
  const xs = points.map((one) => one.x);
  const ys = points.map((one) => one.y);
  const [left, right, low, high] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const fit = Math.min((MAP_WIDTH - 2 * PAD) / (right - left), (MAP_HEIGHT - 2 * PAD) / (high - low));
  const scale = Number.isFinite(fit) ? fit : 0;
  return points
    .map((point) => ({
      id: pointId(point),
      point,
      x: MAP_WIDTH / 2 + (point.x - (left + right) / 2) * scale,
      y: MAP_HEIGHT / 2 - (point.y - (low + high) / 2) * scale,
    }))
    .sort((a, b) => a.x - b.x || a.y - b.y);
}

function apart(a: At, b: At): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

/** The spots drawn over this one, itself included, in drawing order. */
export function stackOf(spots: readonly Spot[], at: At): readonly Spot[] {
  return spots.filter((one) => apart(one, at) <= OVERLAP);
}

export function nearestSpot(spots: readonly Spot[], at: At, reach: number): Spot | null {
  let best: Spot | null = null;
  for (const one of spots) {
    if (apart(one, at) <= reach && (best === null || apart(one, at) < apart(best, at))) best = one;
  }
  return best;
}

/**
 * The spot a press reaches. A press again where marks lie over each other goes
 * on to the next of them, so the ones underneath can be reached.
 */
export function pressedSpot(spots: readonly Spot[], at: At, reach: number, selected: readonly string[], adding: boolean): Spot | null {
  const nearest = nearestSpot(spots, at, reach);
  if (nearest === null) return null;
  const stack = stackOf(spots, nearest);
  if (adding) {
    const chosen = new Set(selected);
    return chosen.has(nearest.id) ? (stack.find((one) => !chosen.has(one.id)) ?? nearest) : nearest;
  }
  const current = selected.length === 1 ? stack.findIndex((one) => one.id === selected[0]) : -1;
  return current < 0 ? nearest : (stack[(current + 1) % stack.length] ?? nearest);
}

/** The selection after a press on a point: alone, or added to and taken from the others. A second press alone clears. */
export function pressPoint(selected: readonly string[], id: string, adding: boolean): readonly string[] {
  if (adding) return selected.includes(id) ? selected.filter((one) => one !== id) : [...selected, id];
  return selected.length === 1 && selected[0] === id ? [] : [id];
}

export function boxPoints(spots: readonly Spot[], from: At, to: At, selected: readonly string[], adding: boolean): readonly string[] {
  const inside = spots
    .filter((one) => one.x >= Math.min(from.x, to.x) && one.x <= Math.max(from.x, to.x) && one.y >= Math.min(from.y, to.y) && one.y <= Math.max(from.y, to.y))
    .map((one) => one.id);
  return adding ? [...new Set([...selected, ...inside])] : inside;
}

/** The nearest spot in a direction, or the same index at the edge. Spots at one position are walked in drawing order. */
export function stepSpot(spots: readonly Spot[], from: number, direction: Direction): number {
  const here = spots[from];
  if (here === undefined) return from;
  const sideways = direction === "left" || direction === "right";
  const sign = direction === "right" || direction === "down" ? 1 : -1;
  const twin = spots[from + sign];
  if (twin !== undefined && twin.x === here.x && twin.y === here.y) return from + sign;
  let best = from;
  let bestRank = Number.POSITIVE_INFINITY;
  spots.forEach((one, at) => {
    const ahead = sign * (sideways ? one.x - here.x : one.y - here.y);
    if (ahead <= 0) return;
    const aside = Math.abs(sideways ? one.y - here.y : one.x - here.x);
    // Anything within 45 degrees of the direction comes before anything outside it.
    const rank = Math.hypot(ahead, aside) + (aside <= ahead ? 0 : MAP_WIDTH * 2);
    if (rank < bestRank || (rank === bestRank && sign < 0)) {
      best = at;
      bestRank = rank;
    }
  });
  return best;
}

/** The occurrences behind the selected points, or behind every point when none is selected, each once. */
export function occurrencesOf(points: readonly ProjectionPoint[], selected: readonly string[]): readonly GalleryOccurrence[] {
  const wanted = new Set(selected);
  const found = new Map<string, GalleryOccurrence>();
  for (const point of points) {
    if (wanted.size > 0 && !wanted.has(pointId(point))) continue;
    found.set(occurrenceKey(point), { asset_id: point.asset_id, occurrence_id: point.occurrence_id });
  }
  return [...found.values()];
}
