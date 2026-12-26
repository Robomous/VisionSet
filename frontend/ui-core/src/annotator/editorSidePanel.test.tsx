import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearPrefs, readPref, writePref } from "../data/prefs";
import { EditorSidePanel } from "./EditorSidePanel";

const KEY = "detail-width:annotator";

function windowWidth(px: number): void {
  window.innerWidth = px;
  fireEvent.resize(window);
}

function mount(onReturnFocus: () => void = () => undefined) {
  return render(
    <EditorSidePanel label="Annotations" onReturnFocus={onReturnFocus}>
      <p>panel</p>
    </EditorSidePanel>,
  );
}

const width = (): string => screen.getByRole("complementary", { name: "Annotations" }).style.width;
const handle = (): HTMLElement => screen.getByRole("separator", { name: "Resize the side panel" });

/** Leftward widens. */
function drag(by: number): void {
  fireEvent.pointerDown(handle(), { button: 0, pointerId: 1, clientX: 1000 });
  fireEvent.pointerMove(handle(), { pointerId: 1, clientX: 1000 - by });
  fireEvent.pointerUp(handle(), { button: 0, pointerId: 1, clientX: 1000 - by });
}

beforeEach(() => windowWidth(1440));
afterEach(() => {
  clearPrefs();
  windowWidth(1024);
});

describe("the editor's side panel", () => {
  it("opens at 256px, is dragged between 256 and 640, and remembers where it was left", () => {
    const { unmount } = mount();
    expect(width()).toBe("256px");

    drag(100);
    expect(width()).toBe("356px");
    expect(readPref(KEY)).toBe("356");
    drag(1000);
    expect(width()).toBe("640px");
    drag(-1000);
    expect(width()).toBe("256px");
    drag(44);

    unmount();
    mount();
    expect(width()).toBe("300px");
  });

  it("moves with the keyboard, which stays on the separator", async () => {
    const back = vi.fn();
    mount(back);
    handle().focus();

    await userEvent.keyboard("{ArrowLeft}");
    expect(width()).toBe("272px");
    await userEvent.keyboard("{End}");
    expect(width()).toBe("640px");
    await userEvent.keyboard("{Enter}");
    expect(width()).toBe("256px");
    expect(readPref(KEY)).toBe("256");
    expect(document.activeElement).toBe(handle());
    expect(back).not.toHaveBeenCalled();
  });

  it("leaves the open tracks their column, and takes its chosen width back when they close", () => {
    const panel = (tracksOpen: boolean) => (
      <EditorSidePanel label="Annotations" onReturnFocus={() => undefined} tracksOpen={tracksOpen}>
        <p>panel</p>
      </EditorSidePanel>
    );
    writePref(KEY, "640");
    const { rerender } = render(panel(false));
    expect(width()).toBe("640px");
    rerender(panel(true));
    expect(width()).toBe("568px");
    rerender(panel(false));
    expect(width()).toBe("640px");
  });

  it("gives the keyboard back after a pointer drag", () => {
    const back = vi.fn();
    mount(back);
    drag(100);
    expect(back).toHaveBeenCalledOnce();
  });

  it("narrows with the window without forgetting the chosen width", () => {
    writePref(KEY, "600");
    mount();
    expect(width()).toBe("600px");

    windowWidth(900);
    expect(width()).toBe("388px");
    expect(handle().getAttribute("aria-valuemax")).toBe("388");
    // A press that moves nothing is not a choice.
    drag(0);
    expect(readPref(KEY)).toBe("600");

    windowWidth(1440);
    expect(width()).toBe("600px");
  });

  it("tells the toasts how far to stand off it, at whatever width it is", () => {
    const inset = (side: string): string => document.documentElement.style.getPropertyValue(`--vs-toast-inset-${side}`);
    const { unmount } = mount();
    expect(inset("right")).toBe("256px");
    expect(inset("bottom")).toBe("3.5rem");
    drag(100);
    expect(inset("right")).toBe("356px");
    unmount();
    expect(inset("right")).toBe("");
    expect(inset("bottom")).toBe("");
  });

  it("reads an unparseable stored width as the default", () => {
    writePref(KEY, "wide");
    mount();
    expect(width()).toBe("256px");
  });
});
