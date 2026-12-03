/**
 * Where focus goes when one of the suggest bar's panels closes.
 *
 * Two answers, by how the panel was opened. From the keyboard, focus returns to
 * the trigger — Radix's default, and where a keyboard user left it. From the
 * pointer, the canvas gets its keyboard back (`onReturnFocus`): the bar sits
 * outside the annotator's root, so a trigger left holding focus would switch
 * `[`, `]`, `Esc` and `↵` off with nothing on screen to say why — the rule
 * `keepCanvasFocus` keeps for every plain button in the bar.
 */

import { useRef, type KeyboardEvent, type PointerEvent } from "react";

export interface ReturnFocusOnClose {
  /** Spread on the trigger: notes how the panel is being opened. */
  readonly trigger: {
    readonly onPointerDown: (event: PointerEvent<HTMLElement>) => void;
    readonly onKeyDown: (event: KeyboardEvent<HTMLElement>) => void;
  };
  /** The content's `onCloseAutoFocus`. */
  readonly onCloseAutoFocus: (event: Event) => void;
}

export function useReturnFocusOnClose(onReturnFocus: (() => void) | undefined): ReturnFocusOnClose {
  const byPointer = useRef(false);
  return {
    trigger: {
      onPointerDown: () => {
        byPointer.current = true;
      },
      onKeyDown: () => {
        byPointer.current = false;
      },
    },
    onCloseAutoFocus: (event) => {
      if (!byPointer.current || onReturnFocus === undefined) return;
      event.preventDefault();
      onReturnFocus();
    },
  };
}
