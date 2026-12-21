import { act, render } from "@testing-library/react";
import { AnnotatorStore } from "@visionset/annotator";
import { useState, type JSX } from "react";
import { describe, expect, it } from "vitest";

import { keyRedo, keyUndo, recordedAccept, undoneAccept } from "./propagationCorrection";
import { useFrameEdits } from "./propagationHistory";
import { IDLE_PROPAGATION, type PropagationOrigin, type PropagationSession } from "./propagationModel";

type Doc = { readonly n: number };

const bump = { label: "bump", apply: (doc: Doc): Doc => ({ n: doc.n + 1 }) };

const STEP = {
  key: "s1",
  origin: { job_id: "job", source_id: "src" } as PropagationOrigin,
  proposals: [],
  written: [{ id: "p2", asset_id: "a2" } as never],
};

const SCOPE = { jobId: "job", sourceIds: ["src"] };

let session: PropagationSession;

function Frame({ store, initial }: { readonly store: AnnotatorStore<Doc>; readonly initial: PropagationSession }): JSX.Element {
  const [now, setNow] = useState(initial);
  session = now;
  useFrameEdits({ store, masks: null, poses: null, scan: null }, now, setNow);
  return <p>{now.history.done.length}</p>;
}

describe("an acceptance as the last step", () => {
  it("stops being the last step at the frame's first edit, undo included, but not when a fresh read replaces the frame", () => {
    const accepted = { ...IDLE_PROPAGATION, history: recordedAccept(IDLE_PROPAGATION.history, STEP) };
    const first = new AnnotatorStore<Doc>({ n: 0 });
    const view = render(<Frame store={first} initial={accepted} />);
    act(() => first.highlightVertex({ id: "a", index: 0 }));
    expect(keyUndo(session.history, SCOPE)?.key).toBe("s1");
    const replaced = new AnnotatorStore<Doc>({ n: 5 });
    view.rerender(<Frame store={replaced} initial={accepted} />);
    expect(keyUndo(session.history, SCOPE)?.key).toBe("s1");
    act(() => replaced.execute(bump));
    expect(keyUndo(session.history, SCOPE)).toBeNull();
    expect(session.history.done).toHaveLength(1);
  });

  it("forgets an undone acceptance once the frame's own undo moves", () => {
    const store = new AnnotatorStore<Doc>({ n: 0 });
    store.execute(bump);
    const undone = { ...IDLE_PROPAGATION, history: undoneAccept(recordedAccept(IDLE_PROPAGATION.history, STEP), "s1") };
    render(<Frame store={store} initial={undone} />);
    expect(keyRedo(session.history, SCOPE)?.key).toBe("s1");
    act(() => void store.undo());
    expect(keyRedo(session.history, SCOPE)).toBeNull();
  });
});
