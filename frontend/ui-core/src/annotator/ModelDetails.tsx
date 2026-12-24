/**
 * How a model made a label, on request: a popover beside the panel, opened from the
 * label's sparkles, its ⋯ menu, or the *Made by* line of a mask or a pose.
 *
 * It opens against the panel's left edge, at the height of what it is about, so it
 * covers the stage and never the list. Opening moves the keyboard into it; closing
 * gives the keyboard back to whatever had it — the canvas after a pointer press,
 * since the triggers refuse the focus, or the trigger after a key.
 */

import { Sparkles } from "lucide-react";
import { useRef, useState, type JSX, type KeyboardEvent, type RefObject } from "react";

import { Popover, PopoverAnchor, PopoverContent, Tooltip, TooltipContent, TooltipTrigger, cn } from "@robomous/ui-core";
import { CopyButton } from "../patterns/CopyButton";
import { keepArrows } from "./keepArrows";
import { keepCanvasFocus } from "./keepCanvasFocus";
import { NOT_RECORDED, type RecordLine } from "./objectRowModel";
import { shortRevision } from "./suggestModels";

/** The popper's anchor: the panel's left edge, at the height of the marker's parent. Measured whenever the popper asks. */
function lineAnchor(marker: RefObject<HTMLElement | null>): { getBoundingClientRect(): DOMRect; readonly contextElement: Element | undefined } {
  return {
    get contextElement() {
      return marker.current ?? undefined;
    },
    getBoundingClientRect() {
      const line = marker.current?.parentElement;
      const box = line?.getBoundingClientRect();
      const edge = line?.closest("aside")?.getBoundingClientRect() ?? box;
      return new DOMRect(edge?.left ?? 0, box?.top ?? 0, 0, box?.height ?? 0);
    },
  };
}

/** Which model it was, as against how it ran. */
function isIdentity({ term }: RecordLine): boolean {
  return term === "Model" || term === "Revision";
}

/** The popover itself, mounted while it is open; its anchor is the element it is placed in. */
export function ModelDetails({
  subject,
  lines,
  testId,
  trigger,
  returnTo,
  onClose,
}: {
  /** What it is about, as its name says it: *object 3*. */
  readonly subject: string;
  readonly lines: readonly RecordLine[];
  readonly testId: string;
  /** The button that toggles it, whose own press must not count as a press outside. */
  readonly trigger: RefObject<HTMLElement | null>;
  /** What had the keyboard before it opened. */
  readonly returnTo: Element | null;
  readonly onClose: () => void;
}): JSX.Element {
  const marker = useRef<HTMLSpanElement | null>(null);
  const content = useRef<HTMLDivElement | null>(null);
  const [anchor] = useState(() => ({ current: lineAnchor(marker) }));
  const identity = lines.filter(isIdentity);
  const run = lines.filter((line) => !isIdentity(line));

  return (
    <>
      <span ref={marker} hidden />
      <Popover open onOpenChange={(open) => !open && onClose()}>
        <PopoverAnchor virtualRef={anchor} />
        <PopoverContent
          ref={content}
          side="left"
          align="start"
          sideOffset={8}
          collisionPadding={8}
          tabIndex={-1}
          aria-label={`Model details of ${subject}`}
          data-testid={testId}
          // The card, not its first button: focusing that would open its tooltip.
          onOpenAutoFocus={(event) => {
            event.preventDefault();
            content.current?.focus({ preventScroll: true });
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            // A press outside that took the focus keeps it.
            if (document.activeElement !== null && document.activeElement !== document.body) return;
            const back = returnTo instanceof HTMLElement && returnTo.isConnected && returnTo !== document.body ? returnTo : trigger.current;
            back?.focus({ preventScroll: true });
          }}
          onInteractOutside={(event) => {
            if (trigger.current?.contains(event.target as Node) === true) event.preventDefault();
          }}
          onKeyDown={(event: KeyboardEvent<HTMLElement>) => {
            // React bubbles a portalled press to the panel: its Escape and its arrows are not for this one.
            if (event.key === "Escape") event.stopPropagation();
            keepArrows(event);
          }}
          className="w-75 gap-0 rounded-xl p-0 motion-reduce:animate-none"
        >
          <h3 className="flex h-9 items-center gap-1.5 px-3 text-sm font-medium">
            <Sparkles aria-hidden="true" className="size-3.5 text-muted-foreground" strokeWidth={1.75} />
            Made by a model
          </h3>
          <Lines lines={identity} testId={testId} />
          {run.length > 0 && <Lines lines={run} testId={testId} />}
        </PopoverContent>
      </Popover>
    </>
  );
}

function Lines({ lines, testId }: { readonly lines: readonly RecordLine[]; readonly testId: string }): JSX.Element {
  return (
    <dl className="grid grid-cols-[4.25rem_minmax(0,1fr)] gap-x-3 gap-y-1 border-t border-border px-3 py-2">
      {lines.map((line) => (
        <Line key={line.term} line={line} testId={`${testId}-${line.term.toLowerCase().replaceAll(" ", "-")}`} />
      ))}
    </dl>
  );
}

function Line({ line: { term, value }, testId }: { readonly line: RecordLine; readonly testId: string }): JSX.Element {
  const recorded = value !== NOT_RECORDED;
  const revision = term === "Revision";
  return (
    <>
      <dt className="py-1 text-muted-foreground">{term}</dt>
      <dd className="flex min-w-0 items-start gap-1.5 py-1">
        <span
          data-testid={testId}
          title={revision ? value : undefined}
          className={cn("min-w-0 [overflow-wrap:anywhere]", !recorded && "text-muted-foreground", revision && recorded && "font-mono")}
        >
          {revision ? shortRevision(value) : value}
        </span>
        {recorded && (term === "Model" || revision) && (
          <CopyButton text={value} label={`Copy ${term.toLowerCase()}`} copiedWords={`${term} copied`} testId={`${testId}-copy`} />
        )}
      </dd>
    </>
  );
}

/** The *Made by* line's button on a mask or a pose, and the popover it opens. */
export function ModelDetailsButton({ subject, lines, testId }: { readonly subject: string; readonly lines: readonly RecordLine[]; readonly testId: string }): JSX.Element {
  const trigger = useRef<HTMLButtonElement | null>(null);
  const [opened, setOpened] = useState<{ readonly from: Element | null } | null>(null);
  const open = opened !== null;
  return (
    <>
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            ref={trigger}
            type="button"
            aria-label={`Model details of ${subject}`}
            aria-haspopup="dialog"
            aria-expanded={open}
            data-testid={`${testId}-open`}
            onMouseDown={keepCanvasFocus}
            onClick={() => setOpened(open ? null : { from: document.activeElement })}
            className="relative grid size-4 shrink-0 place-items-center rounded-[4px] text-muted-foreground outline-none after:absolute after:-inset-1 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/40 aria-expanded:text-foreground"
          >
            <Sparkles className="size-3" aria-hidden="true" />
          </button>
        </TooltipTrigger>
        {!open && <TooltipContent side="left">Model details</TooltipContent>}
      </Tooltip>
      {opened !== null && <ModelDetails subject={subject} lines={lines} testId={testId} trigger={trigger} returnTo={opened.from} onClose={() => setOpened(null)} />}
    </>
  );
}
