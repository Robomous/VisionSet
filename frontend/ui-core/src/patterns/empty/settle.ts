/**
 * How an empty state's drawing arrives: piece by piece, and settling.
 *
 * The accent is the cause. The window comes in as the stage and the front card
 * rises onto it; the accented piece (`.vs-empty-mark`) lands first, with the
 * most bounce, as it is the smallest; then every other piece pops into place
 * by its distance from the accent — the card's pieces, then the window's — so
 * the drawing spreads out from the one thing it is about. Each gap is shorter
 * than the last, so the spread reads as one wave and not a queue.
 *
 *   window        0ms   spring 420ms, bounce .15   from 94%, fades in 180ms
 *   front card   90ms   spring 420ms, bounce .15   16px, from 96%
 *   accent      160ms   spring 380ms, bounce .32   from 40%
 *   card pieces 200ms → +150ms, nearest first    spring 360ms, bounce .24, from 60%
 *   window's    120ms → +220ms, nearest first    spring 360ms, bounce .24, from 70%
 *
 * The words follow on their own steps (`steps.ts`). A piece is anything with a
 * fill, a border, a shadow, or an icon, and carries what is inside it, so the
 * icon in the accent's square travels with the square. Springs are written as
 * `linear()` easings sampled from Apple's duration/bounce model, and played
 * with the Web Animations API on `translate`, `scale` and `opacity` only — the
 * front card's hover lift is a transition and resumes once its spring is done.
 * Under reduced motion the window and the card only fade, together.
 */

import { EASE_OUT, prefersReducedMotion } from "../../lib/motion.js";
import { MARK } from "./accent.js";

function transparent(color: string): boolean {
  return color === "" || color === "transparent" || color === "rgba(0, 0, 0, 0)" || /\/\s*0\)$/.test(color);
}

/** Whether an element draws something of its own. */
function visual(el: Element): boolean {
  if (el instanceof SVGSVGElement) return true;
  if (!(el instanceof HTMLElement)) return false;
  const style = getComputedStyle(el);
  if (!transparent(style.backgroundColor) || style.boxShadow !== "none") return true;
  return (["top", "right", "bottom", "left"] as const).some(
    (side) => parseFloat(style.getPropertyValue(`border-${side}-width`)) > 0 && !transparent(style.getPropertyValue(`border-${side}-color`)),
  );
}

/** The outermost pieces under `root`: a piece carries what is inside it. */
function pieces(root: Element): HTMLElement[] {
  const found: HTMLElement[] = [];
  const walk = (el: Element): void => {
    for (const child of el.children) {
      if (visual(child)) found.push(child as HTMLElement);
      else walk(child);
    }
  };
  walk(root);
  return found;
}

/** Delays that shrink as the group goes on: the `i`th of `n` starts, spread over `span`ms. */
function spread(i: number, n: number, span: number): number {
  if (n <= 1) return 0;
  return span * (1 - (1 - i / (n - 1)) ** 2);
}

export interface Spring {
  readonly easing: string;
  readonly duration: number;
}

/** A spring as a `linear()` easing — Apple's model, where `duration` is the perceived length. */
export function spring(duration: number, bounce: number): Spring {
  const w0 = (2 * Math.PI) / duration;
  const zeta = 1 - bounce;
  const wd = w0 * Math.sqrt(1 - zeta * zeta);
  // Long enough for the overshoot to come back; past that it is still.
  const total = duration * 1.6;
  const samples = 48;
  const points: string[] = [];
  for (let i = 0; i <= samples; i++) {
    const t = (i / samples) * total;
    const x = i === samples ? 1 : 1 - Math.exp(-zeta * w0 * t) * (Math.cos(wd * t) + ((zeta * w0) / wd) * Math.sin(wd * t));
    points.push(x.toFixed(4));
  }
  return { easing: `linear(${points.join(", ")})`, duration: total };
}

const LARGE = spring(420, 0.15);
const ACCENT = spring(380, 0.32);
const PIECE = spring(360, 0.24);

function centre(el: Element): [number, number] {
  const box = el.getBoundingClientRect();
  return [box.left + box.width / 2, box.top + box.height / 2];
}

/**
 * Plays the drawing's entrance on `art` (the drawing's root, window then front
 * card) and returns what stops it. Nothing plays where the Web Animations API
 * does not exist (jsdom): the drawing is simply there.
 */
export function settleIn(art: HTMLElement): () => void {
  const window = art.children[0];
  const card = art.children[1]?.firstElementChild;
  if (!(window instanceof HTMLElement) || !(card instanceof HTMLElement) || typeof card.animate !== "function") return () => {};

  const running: Animation[] = [];
  const play = (el: Element, frames: Keyframe[], delay: number, timing: Spring | number): void => {
    const { easing, duration } = typeof timing === "number" ? { easing: EASE_OUT, duration: timing } : timing;
    running.push(el.animate(frames, { delay, duration, easing, fill: "backwards" }));
  };
  const appear = (el: Element, delay: number, duration = 150): void => play(el, [{ opacity: 0 }, { opacity: 1 }], delay, duration);

  if (prefersReducedMotion()) {
    appear(window, 0, 200);
    appear(card, 0, 200);
    return () => running.forEach((one) => one.cancel());
  }

  const mark = card.querySelector(`.${MARK}`);
  const [cx, cy] = centre(mark ?? card);
  const nearest = (els: readonly HTMLElement[]): HTMLElement[] =>
    els
      .map((el) => {
        const [x, y] = centre(el);
        return { el, d: Math.hypot(x - cx, y - cy) };
      })
      .sort((a, b) => a.d - b.d)
      .map(({ el }) => el);

  play(window, [{ scale: "0.94" }, { scale: "1" }], 0, LARGE);
  appear(window, 0, 180);
  play(card, [{ translate: "0 16px", scale: "0.96" }, { translate: "0 0", scale: "1" }], 90, LARGE);
  appear(card, 90, 180);
  if (mark !== null) {
    play(mark, [{ scale: "0.4" }, { scale: "1" }], 160, ACCENT);
    appear(mark, 160, 120);
  }
  // A piece holding the accent would carry it twice; the accent plays alone.
  const front = nearest(pieces(card).filter((el) => mark === null || (el !== mark && !el.contains(mark))));
  front.forEach((el, i) => {
    const delay = 200 + spread(i, front.length, 150);
    play(el, [{ scale: "0.6" }, { scale: "1" }], delay, PIECE);
    appear(el, delay);
  });
  const back = nearest(pieces(window));
  back.forEach((el, i) => {
    const delay = 120 + spread(i, back.length, 220);
    play(el, [{ scale: "0.7" }, { scale: "1" }], delay, PIECE);
    appear(el, delay);
  });
  return () => running.forEach((one) => one.cancel());
}
