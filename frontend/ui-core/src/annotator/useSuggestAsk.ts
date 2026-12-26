/**
 * One ask of the suggest session: a click, Detect all, or Detect and outline.
 *
 * A server marks the results that restate a stored label, so local edits are saved
 * before it is asked: it has to hold what the page shows. With nothing to save, no
 * save is sent. An ask still waiting on its save is dropped when its session moves
 * on or the page leaves the frame.
 */

import { answered, cleared, refused, type AnnotationDocument, type Answer, type SuggestionState } from "@visionset/annotator";
import { useEffect, useRef, type Dispatch, type RefObject, type SetStateAction } from "react";

import { refusalProse } from "../data/refusals";

export interface SuggestAskOptions {
  readonly session: SuggestionState | null;
  readonly setSession: Dispatch<SetStateAction<SuggestionState | null>>;
  /** The page's save-first step, read when an ask starts. */
  readonly commit: RefObject<(() => Promise<void>) | null>;
  /** The labels on screen, read when an ask starts. */
  readonly labels: () => AnnotationDocument;
}

export interface AskRequest<T> {
  readonly request: () => Promise<T>;
  readonly read: (answer: T) => Answer;
  /** `false` for a model in this browser, which never reads the stored labels. */
  readonly saveFirst: boolean;
}

export interface SuggestAsk {
  /** A newly armed session, numbered past every earlier one so none of their answers can land on it. */
  readonly arm: (fresh: SuggestionState) => void;
  readonly send: <T>(next: SuggestionState, ask: AskRequest<T>) => void;
  /** Drops an ask still waiting on its save: leaving the frame waits on that same save. */
  readonly dropUnsent: () => void;
}

export function useSuggestAsk({ session, setSession, commit, labels }: SuggestAskOptions): SuggestAsk {
  const unsent = useRef<number | null>(null);
  const lastSerial = useRef(0);

  useEffect(() => {
    if (session?.serial !== unsent.current) unsent.current = null;
    if (session !== null) lastSerial.current = session.serial;
  }, [session]);

  function arm(fresh: SuggestionState): void {
    setSession({ ...fresh, serial: lastSerial.current + 1 });
  }

  async function afterSaving<T>(asked: number, request: () => Promise<T>): Promise<{ readonly value: T } | null> {
    unsent.current = asked;
    await commit.current?.();
    if (unsent.current !== asked) return null;
    unsent.current = null;
    return { value: await request() };
  }

  function send<T>(next: SuggestionState, { request, read, saveFirst }: AskRequest<T>): void {
    const asked = next.serial;
    const comparedWith = labels();
    setSession(next);
    const going = saveFirst ? afterSaving(asked, request) : request().then((value) => ({ value }));
    // Two handlers on one promise: a `.catch` after would report a fault of `read` as the model's refusal.
    void going.then(
      (answer) => {
        if (answer === null) return;
        const said = { ...read(answer.value), comparedWith };
        setSession((live) => (live === null ? live : answered(live, asked, said)));
      },
      (error: unknown) => {
        setSession((live) => (live === null ? live : refused(live, asked, refusalProse(error))));
      },
    );
  }

  function dropUnsent(): void {
    const asked = unsent.current;
    if (asked === null) return;
    unsent.current = null;
    setSession((live) => (live?.serial === asked ? cleared(live) : live));
  }

  return { arm, send, dropUnsent };
}
