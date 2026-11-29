/**
 * The error pages' drawing: the product's own canvas — a photo in greys, a
 * street with a building, a sign, a car and a tree — and a bounding box looking
 * for the page (`ErrorPage.tsx`).
 *
 * - **A page that does not exist.** The box looks over the scene on its own,
 *   once: it lands on the car, the sign and the building, tags each for what
 *   it is, and comes back to the empty sky asking for the address that was
 *   asked for. Then it is still. The pointer takes it from there: over a thing,
 *   the box snaps to it the way a labelling tool's does and names it; over the
 *   sky, it follows with crosshairs. A click looks there — and finds no page.
 * - **A record that is gone.** Where the car stood is its dashed outline, and
 *   the box locks onto it — a spring in from wider — tagged with what is gone.
 * - **A screen that stopped working.** The scene slips out of register in
 *   three bands, a red seam at each cut, and the box around it is red.
 *
 * Built from elements and tokens like `EmptyArt`, and the same family: its
 * accent comes through `AccentScope`, so coral marks the box, the one thing
 * the drawing is about, and red only an error. The photo carries an inset
 * outline so it has an edge on any surface, and a film grain so it reads as a
 * picture rather than as a diagram.
 *
 * Decorative to assistive technology: the headline and the button beside it
 * carry the page. The box moves by transitions, so it turns around wherever it
 * is. Its size follows its subject — `width` and `height` on an absolutely
 * placed box with nothing laid out around it, which is the picker's own
 * exception to transform-only. Under reduced motion nothing travels on its own:
 * no look-around, no lock-on, no slip; the box goes where the pointer is, at
 * once.
 */

import { useEffect, useEffectEvent, useId, useLayoutEffect, useRef, useState, type CSSProperties, type JSX, type MouseEvent } from "react";

import { cn } from "@robomous/ui-core";

import { prefersReducedMotion, useReducedMotion } from "../../lib/motion.js";
import { AccentScope } from "../EmptyArt.js";
import { spring } from "../empty/settle.js";

export type ErrorKind = "route" | "record" | "crash";

const W = 320;
const H = 200;

interface Spot {
  readonly x: number;
  readonly y: number;
  readonly w: number;
  readonly h: number;
}
interface Thing extends Spot {
  readonly name: string;
}

/** The scene's things, as the box draws round them. */
const CAR: Thing = { name: "car", x: 154, y: 90, w: 88, h: 46 };
const SIGN: Thing = { name: "sign", x: 102, y: 68, w: 34, h: 64 };
const BUILDING: Thing = { name: "building", x: 24, y: 52, w: 76, h: 82 };
const TREE: Thing = { name: "tree", x: 254, y: 72, w: 44, h: 62 };
const THINGS: readonly Thing[] = [CAR, SIGN, BUILDING, TREE];
/** An empty patch of sky: where the page would be, if there were one. */
const SKY: Spot = { x: 152, y: 24, w: 70, h: 44 };
/** The look-around: three things, then back to the sky. */
const LOOKS: readonly Thing[] = [CAR, SIGN, BUILDING];
const FREE = { w: 64, h: 44 };

const EASE = "ease-[cubic-bezier(0.23,1,0.32,1)]";
const LOCK = spring(420, 0.22);
const SLIP = spring(360, 0.3);
const TICKS = ["-top-1 -left-1 border-t-2 border-l-2", "-top-1 -right-1 border-t-2 border-r-2", "-bottom-1 -left-1 border-b-2 border-l-2", "-right-1 -bottom-1 border-r-2 border-b-2"] as const;

const clamp = (v: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, v));
const inside = (x: number, y: number, s: Spot): boolean => x >= s.x && x <= s.x + s.w && y >= s.y && y <= s.y + s.h;

/** The photo: sky, ground, and the four things on it, in greys. */
function Scene({ gone }: { readonly gone: boolean }): JSX.Element {
  return (
    <>
      <span className="absolute inset-x-0 top-[134px] bottom-0 bg-muted-foreground/10" />
      {[22, 74, 126, 178, 230, 282].map((x) => (
        <span key={x} className="absolute top-[166px] h-0.5 w-5 rounded-full bg-background/60" style={{ left: x }} />
      ))}
      <span className="absolute top-[22px] left-[262px] size-7 rounded-full bg-muted-foreground/10" />
      {/* The building, its windows lit the colour of the sky. */}
      <span className="absolute grid grid-cols-3 content-start gap-2 rounded-t-[3px] bg-muted-foreground/20 p-2.5" style={{ left: 30, top: 58, width: 64, height: 76 }}>
        {Array.from({ length: 9 }, (_, i) => (
          <span key={i} className="h-2 rounded-[1px] bg-muted/80" />
        ))}
      </span>
      <span className="absolute w-[3px] bg-muted-foreground/30" style={{ left: 118, top: 86, height: 48 }} />
      <span className="absolute rounded-[2px] bg-muted-foreground/30" style={{ left: 106, top: 72, width: 27, height: 17 }} />
      <span className="absolute w-1 bg-muted-foreground/25" style={{ left: 274, top: 104, height: 30 }} />
      <span className="absolute size-9 rounded-full bg-muted-foreground/15" style={{ left: 258, top: 76 }} />
      {gone ? (
        // Where the car stood: its outline, and nothing in it.
        <>
          <span className="absolute rounded-t-[9px] border-[1.5px] border-b-0 border-dashed border-muted-foreground/45" style={{ left: 176, top: 96, width: 44, height: 17 }} />
          <span className="absolute rounded-[7px] border-[1.5px] border-dashed border-muted-foreground/45" style={{ left: 160, top: 112, width: 76, height: 22 }} />
        </>
      ) : (
        <>
          <span className="absolute rounded-t-[9px] bg-muted-foreground/20" style={{ left: 176, top: 96, width: 44, height: 18 }} />
          <span className="absolute rounded-[7px] bg-muted-foreground/30" style={{ left: 160, top: 112, width: 76, height: 22 }} />
          <span className="absolute size-3 rounded-full bg-muted-foreground/50 ring-2 ring-muted" style={{ left: 170, top: 128 }} />
          <span className="absolute size-3 rounded-full bg-muted-foreground/50 ring-2 ring-muted" style={{ left: 214, top: 128 }} />
        </>
      )}
    </>
  );
}

const CUTS: readonly { clip: string; shift: number }[] = [
  { clip: "inset(0 0 66% 0)", shift: -7 },
  { clip: "inset(34% 0 33% 0)", shift: 9 },
  { clip: "inset(67% 0 0 0)", shift: -4 },
];

/** Three bands of the same photo; a screen that failed knocks them sideways, a red seam at each cut. */
function Slipped(): JSX.Element {
  const bands = useRef<(HTMLSpanElement | null)[]>([]);
  const reduce = useReducedMotion();
  // The slip is the moment it broke: in register as it arrives, then knocked out of it.
  useLayoutEffect(() => {
    if (reduce) return;
    const playing = bands.current.flatMap((el, i) =>
      el === null || typeof el.animate !== "function" ? [] : [el.animate([{ translate: "0 0" }, { translate: `${CUTS[i]?.shift ?? 0}px 0` }], { delay: 380 + i * 30, duration: SLIP.duration, easing: SLIP.easing, fill: "backwards" })],
    );
    return () => playing.forEach((a) => a.cancel());
  }, [reduce]);
  return (
    <>
      {CUTS.map(({ clip, shift }, i) => (
        <span key={clip} ref={(el) => void (bands.current[i] = el)} className="absolute inset-0" style={{ clipPath: clip, translate: `${shift}px 0` }}>
          <Scene gone={false} />
        </span>
      ))}
      {["33%", "67%"].map((top) => (
        <span key={top} className="vs-empty-step absolute inset-x-0 h-px bg-destructive/70" style={{ top, "--vs-empty-at": "420ms", "--vs-empty-from": "0px", "--vs-empty-for": "200ms" } as CSSProperties} />
      ))}
    </>
  );
}

/** Film grain over the photo, so it reads as a picture. */
function Grain(): JSX.Element {
  const id = useId().replace(/:/g, "");
  return (
    <>
      <svg className="absolute size-0" aria-hidden="true">
        <filter id={`grain-${id}`}>
          <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
      </svg>
      <span className="pointer-events-none absolute inset-0 opacity-[0.08] mix-blend-overlay" style={{ filter: `url(#grain-${id})` }} />
    </>
  );
}

interface BoxState {
  readonly at: Spot;
  readonly tag: string;
  /** Following the pointer through the sky: quick, and with crosshairs. */
  readonly free: boolean;
}

/** The box's resting place and words before anybody touches it. */
function restingBox(kind: ErrorKind, subject: string): BoxState {
  if (kind === "record") return { at: CAR, tag: `${subject} · gone`, free: false };
  if (kind === "crash") return { at: { x: 150, y: 58, w: 96, h: 80 }, tag: "error", free: false };
  return { at: SKY, tag: `${subject}?`, free: false };
}

/** The look-around, once: three things, then the sky again — every stop a look. */
function useLookAround(active: boolean, onLook: (thing: Thing | null) => void): void {
  const look = useEffectEvent(onLook);
  useEffect(() => {
    if (!active || prefersReducedMotion()) return;
    const stops = [...LOOKS, null];
    const timers = stops.map((thing, i) => setTimeout(() => look(thing), 1000 + i * 1250));
    return () => timers.forEach(clearTimeout);
  }, [active]);
}

/** Where the box goes for a point on the canvas: snapped to a thing under it, or free in the sky. */
function aimAt(x: number, y: number, subject: string): BoxState {
  const thing = THINGS.find((t) => inside(x, y, t));
  if (thing !== undefined) return { at: thing, tag: thing.name, free: false };
  return { at: { x: clamp(x - FREE.w / 2, 4, W - FREE.w - 4), y: clamp(y - FREE.h / 2, 20, H - FREE.h - 4), ...FREE }, tag: `${subject}?`, free: true };
}

const pointOf = (e: MouseEvent<HTMLElement>): [number, number] => {
  const r = e.currentTarget.getBoundingClientRect();
  return [e.clientX - r.left, e.clientY - r.top];
};

/** What the corner pill says. */
function countOf(kind: ErrorKind, looks: number): string {
  if (kind === "record") return "0 of 1 found";
  if (kind === "crash") return "out of register";
  return `${looks} ${looks === 1 ? "look" : "looks"} · 0 pages`;
}

/** What the tag says: the box's own word, or — just after a look — that no page was there. */
function tagOf(box: BoxState, looked: boolean): string {
  if (!looked) return box.tag;
  return box.free ? "nothing here" : `${box.tag} · not a page`;
}

/**
 * The box's life on a missing page: the look-around until the pointer arrives,
 * then the pointer's; a click is a look. Anywhere else the box stays put.
 */
function useBox(kind: ErrorKind, subject: string) {
  const steerable = kind === "route";
  const rest = restingBox(kind, subject);
  const [box, setBox] = useState<BoxState>(rest);
  const [looks, setLooks] = useState(0);
  const [touched, setTouched] = useState(false);
  const [looked, setLooked] = useState<{ n: number } | null>(null);

  useLookAround(steerable && !touched, (thing) => {
    setBox(thing === null ? rest : { at: thing, tag: thing.name, free: false });
    if (thing !== null) setLooks((n) => n + 1);
  });

  // A look that found nothing says so for a moment, then the box is the pointer's again.
  useEffect(() => {
    if (looked === null) return;
    const t = setTimeout(() => setLooked(null), 1200);
    return () => clearTimeout(t);
  }, [looked]);

  const handlers = steerable
    ? {
        onPointerMove: (e: MouseEvent<HTMLElement>) => {
          setTouched(true);
          if (looked === null) setBox(aimAt(...pointOf(e), subject));
        },
        onPointerLeave: () => {
          if (touched && looked === null) setBox(rest);
        },
        onClick: (e: MouseEvent<HTMLElement>) => {
          setTouched(true);
          setBox(aimAt(...pointOf(e), subject));
          setLooks((n) => n + 1);
          setLooked((l) => ({ n: (l?.n ?? 0) + 1 }));
        },
      }
    : {};
  return { box, looked, count: countOf(kind, looks), handlers };
}

/** The box: drawn in from its corner on arrival; a gone record's locks on from wider. */
function Frame({ kind, box, looked, colour }: { readonly kind: ErrorKind; readonly box: BoxState; readonly looked: { n: number } | null; readonly colour: string }): JSX.Element {
  const reduce = useReducedMotion();
  const frame = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const el = frame.current;
    if (el === null || typeof el.animate !== "function") return;
    const playing: Animation[] = [el.animate([{ clipPath: "inset(0 100% 100% 0)" }, { clipPath: "inset(-20px -8px -8px -8px)" }], { delay: 280, duration: 260, easing: "cubic-bezier(0.23, 1, 0.32, 1)", fill: "backwards" })];
    if (kind === "record" && !reduce) playing.push(el.animate([{ scale: "1.35" }, { scale: "1" }], { delay: 280, duration: LOCK.duration, easing: LOCK.easing, fill: "backwards" }));
    return () => playing.forEach((a) => a.cancel());
  }, [kind, reduce]);
  // A second look restarts the shake by swapping between its two names.
  const no = looked === null ? undefined : looked.n % 2 === 0 ? "vs-viewfinder-no-b" : "vs-viewfinder-no-a";
  return (
    <span
      ref={frame}
      data-box=""
      className={cn("absolute top-0 left-0 rounded-[3px] border-[1.5px] transition-[translate,width,height] motion-reduce:transition-none", box.free ? "duration-150" : "duration-300", EASE, no)}
      style={{ translate: `${box.at.x}px ${box.at.y}px`, width: box.at.w, height: box.at.h, borderColor: colour }}
    >
      <span className="vs-viewfinder-tag absolute -top-[17px] -left-[1.5px] rounded-[3px] px-1.5 text-[10px] leading-[15px] font-medium whitespace-nowrap" style={{ backgroundColor: colour }} data-tag="">
        {tagOf(box, looked !== null)}
      </span>
      {TICKS.map((c) => (
        <span key={c} className={cn("absolute size-2.5 rounded-[1px]", c)} style={{ borderColor: colour }} />
      ))}
    </span>
  );
}

/** Crosshairs through the box's centre, while it is free in the sky. */
function Crosshairs({ box }: { readonly box: BoxState }): JSX.Element {
  const shown = box.free ? "opacity-100" : "opacity-0";
  return (
    <>
      <span className={cn("pointer-events-none absolute inset-x-0 top-0 h-px bg-foreground/15 transition-opacity duration-150", shown)} style={{ translate: `0 ${box.at.y + box.at.h / 2}px` }} />
      <span className={cn("pointer-events-none absolute inset-y-0 left-0 w-px bg-foreground/15 transition-opacity duration-150", shown)} style={{ translate: `${box.at.x + box.at.w / 2}px 0` }} />
    </>
  );
}

export interface ViewfinderArtProps {
  readonly kind: ErrorKind;
  /** What the box asks for or names: the address's last segment, or the record's noun. */
  readonly subject: string;
}

export function ViewfinderArt({ kind, subject }: ViewfinderArtProps): JSX.Element {
  const { box, looked, count, handlers } = useBox(kind, subject);
  const colour = kind === "crash" ? "var(--color-destructive)" : "var(--vs-empty-accent)";
  return (
    <AccentScope
      aria-hidden="true"
      data-art="viewfinder"
      data-kind={kind}
      className={cn("vs-empty-step relative isolate shrink-0 overflow-hidden rounded-xl bg-muted shadow-sm outline-1 -outline-offset-1 outline-foreground/10", kind === "route" && "cursor-crosshair")}
      style={{ width: W, height: H, "--vs-empty-at": "0ms", "--vs-empty-from": "8px", "--vs-empty-for": "320ms" } as CSSProperties}
      {...handlers}
    >
      {kind === "crash" ? <Slipped /> : <Scene gone={kind === "record"} />}
      <Grain />
      <Crosshairs box={box} />
      <Frame kind={kind} box={box} looked={looked} colour={colour} />
      <span className="absolute right-2 bottom-2 rounded-full bg-background/85 px-2 py-0.5 text-[10px] leading-4 text-muted-foreground tabular-nums" data-count="">
        {count}
      </span>
    </AccentScope>
  );
}
