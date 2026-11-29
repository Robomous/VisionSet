/**
 * One item's menu behind its two anchors: what a right-click and the ⋯ open is
 * one list, a withheld entry stays in place saying why and refuses the press,
 * and a group with nothing in it leaves no separator behind.
 */

import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Pencil, Trash2 } from "lucide-react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { stubResizeObserver } from "../testing/resizeObserver.js";
import { ItemContextMenu, ItemMenuButton } from "./ItemMenu";
import { presentGroups, type MenuGroups } from "./itemMenuModel";

beforeEach(() => stubResizeObserver());

function groups(onRename = vi.fn(), onDelete = vi.fn()): MenuGroups {
  return [
    [{ kind: "action", id: "rename", label: "Rename…", icon: Pencil, shortcut: "F2", testId: "rename", onSelect: onRename }],
    [null, false],
    [{ kind: "action", id: "delete", label: "Delete…", icon: Trash2, destructive: true, reason: "An approved batch keeps its history", testId: "delete", onSelect: onDelete }],
  ];
}

describe("ItemContextMenu", () => {
  it("opens on a right-click and runs the chosen action", async () => {
    const onRename = vi.fn();
    const onOpenChange = vi.fn();
    render(
      <ItemContextMenu groups={groups(onRename)} onOpenChange={onOpenChange} testId="menu">
        <div data-testid="item">Batch 12</div>
      </ItemContextMenu>,
    );
    fireEvent.contextMenu(screen.getByTestId("item"));
    const menu = await screen.findByTestId("menu");
    expect(onOpenChange).toHaveBeenCalledWith(true);
    expect(screen.getByTestId("item").getAttribute("data-state")).toBe("open");
    // Two groups drawn, so one separator: the empty middle group left nothing.
    expect(within(menu).getAllByRole("separator")).toHaveLength(1);
    await userEvent.click(within(menu).getByTestId("rename"));
    expect(onRename).toHaveBeenCalledTimes(1);
  });

  it("keeps a withheld action in place, says why, and refuses it", async () => {
    const onDelete = vi.fn();
    render(
      <ItemContextMenu groups={groups(vi.fn(), onDelete)} testId="menu">
        <div data-testid="item">Batch 12</div>
      </ItemContextMenu>,
    );
    fireEvent.contextMenu(screen.getByTestId("item"));
    const doomed = within(await screen.findByTestId("menu")).getByTestId("delete");
    expect(doomed.getAttribute("data-disabled")).toBe("");
    expect(doomed.textContent).toContain("An approved batch keeps its history");
    // Drawn plain, not red: nothing destructive can happen from it.
    expect(doomed.getAttribute("data-variant")).toBe("default");
    fireEvent.click(doomed);
    expect(onDelete).not.toHaveBeenCalled();
  });

  it("leaves the browser's menu alone when disabled", () => {
    render(
      <ItemContextMenu groups={groups()} disabled testId="menu">
        <div data-testid="item">Batch 12</div>
      </ItemContextMenu>,
    );
    const event = fireEvent.contextMenu(screen.getByTestId("item"));
    expect(event).toBe(true);
    expect(screen.queryByTestId("menu")).toBeNull();
  });
});

describe("ItemMenuButton", () => {
  it("opens the same list under the ⋯", async () => {
    render(<ItemMenuButton groups={groups()} label="Actions for Batch 12" menuTestId="menu" />);
    await userEvent.click(screen.getByRole("button", { name: "Actions for Batch 12" }));
    const menu = await screen.findByTestId("menu");
    expect(within(menu).getByTestId("rename").textContent).toContain("Rename…");
    expect(within(menu).getByTestId("delete").textContent).toContain("An approved batch keeps its history");
  });
});

describe("presentGroups", () => {
  it("drops absent entries, then empty groups", () => {
    expect(presentGroups(groups()).map((group) => group.map((entry) => entry.id))).toEqual([["rename"], ["delete"]]);
  });
});
