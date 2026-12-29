import { render, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import { DeletedElsewhereNotice } from "./DeletedElsewhereNotice";

it("still offers the drop, and says why storing is not, on a frame that takes no writes", async () => {
  const onDrop = vi.fn();
  const onRestore = vi.fn();
  render(
    <DeletedElsewhereNotice names={["crate 1"]} noun="image" restoreWithheld="Viewing only" onDrop={onDrop} onRestore={onRestore} />,
  );
  expect(screen.getByTestId("deleted-elsewhere").textContent).toContain("Viewing only");
  await userEvent.click(screen.getByTestId("deleted-elsewhere-restore"));
  await userEvent.click(screen.getByTestId("deleted-elsewhere-drop"));
  expect(onRestore).not.toHaveBeenCalled();
  expect(onDrop).toHaveBeenCalledOnce();
});

it("names a few of many labels and counts the rest", () => {
  const names = Array.from({ length: 8 }, (_, index) => `crate ${index + 1}`);
  render(<DeletedElsewhereNotice names={names} noun="image" restoreWithheld={null} onDrop={vi.fn()} onRestore={vi.fn()} />);
  expect(screen.getByText("crate 1, crate 2, crate 3, crate 4, crate 5, crate 6 and 2 more")).toBeDefined();
  expect(screen.getByText("8 labels you edited were deleted elsewhere")).toBeDefined();
});
