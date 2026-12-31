/**
 * The classes region: the height rule and the hotkeys.
 *
 * Driven through `ClassRegion` directly rather than through `AnnotationPage`,
 * unlike `topBar.test.tsx` — every claim here is about this component's own
 * arithmetic and none of it is about wiring, which is what that file covers from
 * the other end.
 *
 * **The height is asserted as the style the rule produces, not as pixels.** jsdom
 * has no layout, so `getBoundingClientRect` answers zero for everything and a test
 * reading real geometry would pass over any rule at all. What a component test
 * *can* prove is that the number handed to the browser is the one the rule says,
 * and that the list is the thing that scrolls; whether six rows of 28px actually
 * come out 168px tall is `e2e/annotate.spec.ts`'s, in a browser.
 */

import { render, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AnnotationSchema } from "@visionset/annotator";
import type { JSX } from "react";

import { TooltipProvider } from "@robomous/ui-core";
import { stubResizeObserver } from "../testing/resizeObserver.js";

import { ClassRegion } from "./ClassRegion";
import {
  CLASS_ROW_PX,
  MAX_CLASS_ROWS,
  MIN_CLASS_ROWS,
  classListHeight,
} from "./classRegionLayout";

// The keypoints row is a Tooltip trigger. See `testing/resizeObserver.ts`.
beforeEach(() => stubResizeObserver());
afterEach(() => {
  vi.unstubAllGlobals();
});

/** A schema of `n` classes, named so the row order is readable in a failure. */
function schemaOf(n: number): AnnotationSchema {
  return {
    project_id: "p",
    version: 1,
    description: null,
    created_at: null,
    provenance: "curated",
    classes: Array.from({ length: n }, (_unused, index) => ({
      name: `class-${index + 1}`,
      geometries: index % 2 === 0 ? ["bbox"] : ["polygon"],
      color: null,
      attributes: [],
    })),
  } as unknown as AnnotationSchema;
}

function mount(n: number, overrides: Partial<Parameters<typeof ClassRegion>[0]> = {}): JSX.Element {
  return (
    // The region carries tooltips (the add button, a read-only row's reason), and
    // the page's provider is not in a component-level render.
    <TooltipProvider>
      <ClassRegion
        schema={schemaOf(n)}
        activeClass={null}
        onActivateClass={vi.fn()}
        {...overrides}
      />
    </TooltipProvider>
  );
}

/** The list viewport's height in pixels, as the component actually set it. */
function listHeight(): number {
  return Number.parseInt(screen.getByTestId("class-list").style.height, 10);
}

describe("where the keyboard goes after a pick", () => {
  it("returns to the view for the pointer, and stays on the row for the keyboard", async () => {
    const onReturnFocus = vi.fn();
    const onActivateClass = vi.fn();
    render(mount(2, { onReturnFocus, onActivateClass }));
    const row = screen.getByTestId("class-row-class-1");

    row.focus();
    await userEvent.keyboard("{Enter}");
    expect(onActivateClass).toHaveBeenCalledTimes(1);
    expect(onReturnFocus).not.toHaveBeenCalled();

    await userEvent.click(row);
    expect(onActivateClass).toHaveBeenCalledTimes(2);
    expect(onReturnFocus).toHaveBeenCalledTimes(1);
  });
});

describe("the height rule", () => {
  it("gives a small schema exactly its rows, so no empty row sits above Objects", () => {
    // The floor is one row: three left a two-class schema over an empty row.
    render(mount(1));

    expect(MIN_CLASS_ROWS).toBe(1);
    expect(listHeight()).toBe(CLASS_ROW_PX);
    expect(screen.getByTestId("class-list").getAttribute("data-rows")).toBe("1");
  });

  it("grows one row per class between the floor and the cap", () => {
    render(mount(5));

    expect(listHeight()).toBe(5 * CLASS_ROW_PX);
  });

  it("shows exactly the cap when the schema has exactly that many", () => {
    render(mount(MAX_CLASS_ROWS));

    expect(listHeight()).toBe(MAX_CLASS_ROWS * CLASS_ROW_PX);
  });

  it("stops growing at the cap and scrolls the surplus instead", () => {
    // The claim the cap exists for: twelve classes must not push the objects
    // region off the bottom of the panel. The region is fixed at six rows and
    // the rest is reachable by scrolling *inside* it.
    render(mount(12));

    expect(listHeight()).toBe(MAX_CLASS_ROWS * CLASS_ROW_PX);
    expect(screen.getByTestId("class-list").className).toContain("overflow-y-auto");
    // All twelve are rendered — the cap is a viewport, not a truncation, so
    // scrolling reaches the twelfth rather than a "3 more" nobody can open.
    expect(screen.getByTestId("class-row-class-12")).toBeDefined();
  });

  it("does not move when the filter narrows the list", async () => {
    // Height from the schema's count, never the filtered one. A region that
    // resized on every keystroke would reflow the objects region under it, which
    // is the controls-moving-under-the-cursor problem the top bar guards against.
    render(mount(12));
    const before = listHeight();

    await userEvent.type(screen.getByTestId("class-filter"), "class-1");

    expect(listHeight()).toBe(before);
  });

  it("is the same arithmetic whether it is called or rendered", () => {
    // `classListHeight` is exported so the rule is checkable as a function; this
    // is what stops it becoming a second spelling of what the component does.
    expect(classListHeight(0)).toBe(MIN_CLASS_ROWS * CLASS_ROW_PX);
    expect(classListHeight(1)).toBe(MIN_CLASS_ROWS * CLASS_ROW_PX);
    expect(classListHeight(4)).toBe(4 * CLASS_ROW_PX);
    expect(classListHeight(99)).toBe(MAX_CLASS_ROWS * CLASS_ROW_PX);
  });
});

describe("the rule's numbers", () => {
  it("is six 28px rows at most, so the drawn objects keep the room", () => {
    // The calm rows: one 28px rhythm for both lists, and a cap that leaves a
    // 700px window more than a handful of objects.
    expect(CLASS_ROW_PX).toBe(28);
    expect(MAX_CLASS_ROWS).toBe(6);
    expect(classListHeight(12)).toBe(168);
  });
});

describe("how many of each are on the frame", () => {
  it("ends each row in its count, with a zero there but faint", () => {
    const counts = new Map([["class-1", 3]]);
    render(mount(2, { counts }));

    expect(screen.getByTestId("class-row-class-1-count").textContent).toBe(", 3 on this frame");
    const zero = screen.getByTestId("class-row-class-2-count");
    expect(zero.textContent).toBe(", 0 on this frame");
    expect(zero.className).toContain("text-muted-foreground/40");
  });

  it("says no count at all where it is shown with no frame behind it", () => {
    render(mount(2));
    expect(screen.queryByTestId("class-row-class-1-count")).toBeNull();
  });
});

describe("the hotkeys the rows advertise", () => {
  it("numbers the first nine in schema order and nothing after them", () => {
    render(mount(12));

    expect(screen.getByTestId("class-row-class-1").textContent).toContain("1");
    expect(screen.getByTestId("class-row-class-9").textContent).toContain("9");
    // The tenth answers to no digit, so its keycap is empty — a key badge on a
    // row the key does not reach is the lie `ReassignMenu` refuses to tell. The
    // row's text is then the name alone.
    expect(screen.getByTestId("class-row-class-10").textContent).toBe("class-10");
  });
});

describe("the empty schema", () => {
  // This region carries no refusal machinery, because the reason for it is gone:
  // the read-only mode renders no classes region at all, so a
  // region that exists is always armable. `panel.test.tsx` holds the absence.
  it("invites a first class rather than showing an empty list", () => {
    render(mount(0, { onAddClass: vi.fn() }));

    expect(screen.getByTestId("classes-empty")).toBeDefined();
    expect(screen.queryByTestId("class-list")).toBeNull();
  });
});

describe("a class row", () => {
  /** One class taking two shapes, one taking a third, one taking only a tag. */
  const MIXED = {
    project_id: "p",
    version: 1,
    description: null,
    created_at: null,
    provenance: "curated",
    classes: [
      { name: "car", geometries: ["bbox", "polygon"], color: null, attributes: [] },
      { name: "lane", geometries: ["polyline"], color: null, attributes: [] },
      { name: "weather", geometries: ["classification_tag"], color: null, attributes: [] },
    ],
  } as unknown as AnnotationSchema;

  function mountMixed(overrides: Partial<Parameters<typeof ClassRegion>[0]> = {}): JSX.Element {
    return (
      <TooltipProvider>
        <ClassRegion schema={MIXED} activeClass="car" onActivateClass={vi.fn()} {...overrides} />
      </TooltipProvider>
    );
  }

  it("is one button and nothing else, because the shape is chosen on the rail", () => {
    // A class that admits two shapes used to carry a chip per shape. The shape is
    // the rail's now, so the row is a single tab stop whose press only picks the
    // class — there is nothing inside it left to press.
    render(mountMixed());

    const row = screen.getByTestId("class-row-car");
    expect(row.tagName).toBe("BUTTON");
    expect(row.querySelectorAll("button")).toHaveLength(0);
    expect(screen.queryByTestId("class-row-car-shape-bbox")).toBeNull();
    expect(screen.queryByTestId("class-row-car-shape-polygon")).toBeNull();
    expect(screen.queryByTestId("class-row-lane-shape-polyline")).toBeNull();
  });

  it("arms the class on a press, from the row or from its name", async () => {
    const onActivateClass = vi.fn();
    render(mountMixed({ activeClass: "lane", onActivateClass }));

    await userEvent.click(screen.getByTestId("class-row-car"));
    await userEvent.click(screen.getByTestId("class-row-car-name"));

    expect(onActivateClass).toHaveBeenCalledTimes(2);
    expect(onActivateClass).toHaveBeenNthCalledWith(1, "car");
    expect(onActivateClass).toHaveBeenNthCalledWith(2, "car");
  });

  it("marks the armed class, and only that one", () => {
    render(mountMixed({ activeClass: "lane" }));

    expect(screen.getByTestId("class-row-lane").getAttribute("aria-current")).toBe("true");
    expect(screen.getByTestId("class-row-lane").getAttribute("data-selected")).toBe("true");
    expect(screen.getByTestId("class-row-car").getAttribute("aria-current")).toBeNull();
    expect(screen.getByTestId("class-row-car").getAttribute("data-selected")).toBeNull();
  });

  it("lists a class declaring a tag beside a box once, as the box's row", () => {
    // The tag has no canvas gesture and is assigned in the Tags section, so the
    // class is listed exactly as if the tag were not declared.
    const tagAndBox = {
      ...MIXED,
      classes: [
        { name: "car", geometries: ["bbox", "classification_tag"], color: null, attributes: [] },
      ],
    } as unknown as AnnotationSchema;
    render(mountMixed({ schema: tagAndBox }));

    expect(screen.getAllByTestId(/^class-row-[^-]+$/)).toHaveLength(1);
    expect(screen.getByTestId("class-row-car").getAttribute("aria-disabled")).toBeNull();
  });

  it("leaves a class that can only be tagged out of the list altogether", () => {
    // No canvas gesture, so no row — and no share of the region, since the height
    // rule reads the same count.
    render(mountMixed());

    expect(screen.queryByTestId("class-row-weather")).toBeNull();
    // car, lane. Not weather. The count is the number alone: the head already
    // says "Classes".
    expect(screen.getByTestId("class-count").textContent).toBe("2");
  });

  it("lists a keypoints class as an ordinary row that arms it, since the pose tool draws one", async () => {
    const keypoints = {
      ...MIXED,
      classes: [
        { name: "pose", geometries: ["keypoints"], color: null, attributes: [] },
        { name: "car", geometries: ["bbox"], color: null, attributes: [] },
      ],
    } as unknown as AnnotationSchema;
    const onActivateClass = vi.fn();
    render(mountMixed({ schema: keypoints, onActivateClass }));

    const row = screen.getByTestId("class-row-pose");
    expect(row.getAttribute("aria-disabled")).toBeNull();
    expect(screen.getByTestId("class-count").textContent).toBe("2");

    await userEvent.click(row);

    expect(onActivateClass).toHaveBeenCalledWith("pose");
  });
});
