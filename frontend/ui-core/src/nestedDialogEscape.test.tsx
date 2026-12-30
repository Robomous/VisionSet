import { useState } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { Dialog, DialogContent, DialogTitle, Sheet, SheetContent, SheetTitle } from "@robomous/ui-core";

function Panel() {
  const [panelOpen, setPanelOpen] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  return (
    <Sheet open={panelOpen} onOpenChange={setPanelOpen}>
      <SheetContent>
        <SheetTitle>Panel</SheetTitle>
        <button type="button" data-testid="trigger" onClick={() => setDialogOpen(true)}>
          Delete
        </button>
        <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
          <DialogContent data-testid="dialog">
            <DialogTitle>Confirm</DialogTitle>
          </DialogContent>
        </Dialog>
      </SheetContent>
    </Sheet>
  );
}

const find = (id: string) => document.querySelector<HTMLElement>(`[data-testid="${id}"]`);

// `act` settles every effect before it returns, which hides the moment this test is about.
beforeEach(() => vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", false));
afterEach(() => vi.unstubAllGlobals());

test("Escape pressed the moment a dialog appears closes it and not the sheet underneath", async () => {
  const root = createRoot(document.body.appendChild(document.createElement("div")));
  try {
    root.render(<Panel />);
    await vi.waitFor(() => expect(find("trigger")).not.toBeNull());

    const appeared = new Promise<void>((resolve) => {
      const observer = new MutationObserver(() => {
        if (find("dialog") === null) return;
        observer.disconnect();
        resolve();
      });
      observer.observe(document.body, { childList: true, subtree: true });
    });
    find("trigger")!.click();
    await appeared;
    document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));

    await vi.waitFor(() => expect(find("dialog")).toBeNull());
    expect(find("trigger")).not.toBeNull();
  } finally {
    root.unmount();
  }
});
