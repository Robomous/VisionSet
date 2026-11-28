/**
 * `EmptyState` and the drawing it carries.
 *
 * What is pinned is the contract a screen relies on: which drawing it gets,
 * that the drawing is decoration to a screen reader, that an absent action
 * leaves nothing behind, and that a table row's state reads as one sentence.
 * How the drawing looks is the stylesheet's and a browser's to show.
 */

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { EmptyState } from "./AsyncStates";
import { EmptyArt, type EmptyArtName } from "./EmptyArt";

const NAMED: readonly EmptyArtName[] = ["projects", "images", "classes", "models", "dataset", "versions", "search", "success", "error", "batches"];

function art(container: HTMLElement): HTMLElement {
  const found = container.querySelector<HTMLElement>("[data-art]");
  if (found === null) throw new Error("no drawing");
  return found;
}

describe("EmptyState", () => {
  it("names the space, explains it and offers the action", () => {
    render(<EmptyState art="projects" title="No projects yet" description="A project holds a schema." action={<button type="button">New project</button>} />);
    expect(screen.getByText("No projects yet")).not.toBeNull();
    expect(screen.getByText("A project holds a schema.")).not.toBeNull();
    expect(screen.getByRole("button", { name: "New project" })).not.toBeNull();
  });

  it("draws the space's own motif when it is given one", () => {
    const { container } = render(<EmptyState art="dataset" title="Nothing promoted yet" />);
    expect(art(container).dataset.art).toBe("dataset");
  });

  it("falls back to a plain drawing whose front card holds the icon", () => {
    const { container } = render(<EmptyState title="No such page" icon={<svg data-testid="compass" />} />);
    expect(art(container).dataset.art).toBe("plain");
    expect(art(container).querySelector("[data-testid=compass]")).not.toBeNull();
  });

  it("gives the plain drawing an icon of its own when a screen passes none", () => {
    const { container } = render(<EmptyState title="Nothing here" />);
    expect(art(container).querySelector("svg")).not.toBeNull();
  });

  it("hides the drawing from assistive technology", () => {
    const { container } = render(<EmptyState art="models" title="Connect a model" />);
    expect(art(container).getAttribute("aria-hidden")).toBe("true");
    expect(art(container).textContent).toBe("");
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("renders no action slot when there is no action", () => {
    const { container } = render(<EmptyState title="No exporters installed" description="Exporters ship as plugins." action={false} />);
    // The drawing, the headline and the line — nothing standing in for the action.
    expect(art(container).parentElement?.children).toHaveLength(3);
  });

  it("draws smaller in a pane", () => {
    const { container } = render(<EmptyState title="No versions yet" art="versions" size="compact" />);
    expect(art(container).dataset.size).toBe("compact");
  });

  it("in a table row, draws the front card alone and reads as one sentence", () => {
    const { container } = render(
      <EmptyState size="inline" art="batches" data-testid="none" title="No batches yet." description="Adding images creates the first one." action={<button type="button">Add images</button>} />,
    );
    expect(art(container).dataset.size).toBe("inline");
    expect(screen.getByTestId("none").textContent).toBe("No batches yet. Adding images creates the first one.Add images");
  });
});

describe("EmptyArt", () => {
  it.each(NAMED)("has a drawing for %s: a window behind and a front card", (name) => {
    const { container } = render(<EmptyArt name={name} />);
    expect(art(container).dataset.art).toBe(name);
    expect(art(container).children).toHaveLength(2);
  });

  it("reads the brand only through its own accent variables", () => {
    const { container } = render(<EmptyArt name="projects" />);
    expect(art(container).style.getPropertyValue("--vs-empty-accent")).toContain("--brand");
  });
});
