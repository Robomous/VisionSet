import { render, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { progressCellClass } from "../screens/batchState";
import { TimelineHelp } from "./TimelineHelp";
import { MARK_WORDS, SCORE_RULES, SIGN_WORDS, TIMELINE_HELP } from "./trackTimelineModel";

function renderHelp(): { readonly outer: ReturnType<typeof vi.fn> } {
  const outer = vi.fn();
  render(
    <div onKeyDown={(event) => outer(event.key)}>
      <TimelineHelp />
    </div>,
  );
  return { outer };
}

async function openByKeyboard(key: "{Enter}" | " "): Promise<HTMLElement> {
  await userEvent.tab();
  const button = screen.getByRole("button", { name: "What the marks mean" });
  expect(document.activeElement).toBe(button);
  await userEvent.keyboard(key);
  return screen.findByTestId("timeline-help-panel");
}

describe("the timeline's help", () => {
  it("opens from its button by Enter, takes the focus inside, and names every mark and sign in words", async () => {
    renderHelp();
    const panel = await openByKeyboard("{Enter}");
    expect(within(panel).getByRole("heading", { name: "What the marks mean" })).toBeTruthy();
    await waitFor(() => expect(panel.contains(document.activeElement)).toBe(true));

    const entries = within(panel).getAllByTestId("timeline-help-entry");
    const words = entries.map((one) => one.querySelector("p")?.textContent);
    expect(words).toEqual(TIMELINE_HELP.flatMap((group) => group.entries.map((one) => one.words)));
    for (const said of [...Object.values(MARK_WORDS), ...Object.values(SIGN_WORDS), ...SCORE_RULES]) expect(panel.textContent).toContain(said);
    for (const mark of Object.keys(MARK_WORDS)) expect(panel.querySelector(`svg[data-mark="${mark}"]`)).not.toBeNull();
    expect(panel.querySelector("svg[data-low]")).not.toBeNull();
    const labels = [...panel.querySelectorAll("[aria-label], [title]")].flatMap((one) => [one.getAttribute("aria-label"), one.getAttribute("title")]);
    expect([panel.textContent, ...labels].join(" ")).not.toContain("%");
  });

  it("scrolls in a region the keyboard can reach and that rings when focused", async () => {
    renderHelp();
    const panel = await openByKeyboard("{Enter}");
    const region = panel.firstElementChild as HTMLElement;
    expect(region.getAttribute("tabindex")).toBe("0");
    expect(region.className).toContain("overflow-y-auto");
    expect(region.className).toContain("focus-visible:ring-2");
    expect(region.className).toContain("focus-visible:ring-foreground");
    expect(screen.getByRole("button", { name: "What the marks mean" }).className).toContain("focus-visible:ring-2");
  });

  it("draws annotated and accepted, which the strip tints alike, as one swatch", async () => {
    renderHelp();
    const panel = await openByKeyboard("{Enter}");
    expect(progressCellClass("annotated")).toBe(progressCellClass("accepted"));
    const tints = within(panel).getAllByTestId("timeline-help-tint").map((one) => one.textContent?.trim());
    expect(tints).toEqual(["unannotated", "pre-labeled", "annotated or accepted", "in review", "skipped"]);
  });

  it("opens by Space too, and Escape closes only the help and gives the focus back to its button", async () => {
    const { outer } = renderHelp();
    await openByKeyboard(" ");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByTestId("timeline-help-panel")).toBeNull());
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "What the marks mean" }));
    expect(outer).not.toHaveBeenCalledWith("Escape");
  });
});
