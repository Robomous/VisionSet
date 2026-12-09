/**
 * The tool palette's contract: which buttons exist, which one is lit, and what a
 * press emits.
 *
 * The gesture itself — press the box tool, drag, get an object — is a browser
 * claim and lives in `e2e/annotate.spec.ts`. jsdom has no layout, so a drag here
 * would prove nothing about the thing that was broken.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { TooltipProvider } from "@robomous/ui-core";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { ToolPalette } from "./ToolPalette";
import { toolChoices } from "./toolChoices";

// Every button below is a Tooltip trigger, and `userEvent.click` opens the
// tooltip on its way to the press. See `testing/resizeObserver.ts`.
beforeEach(() => {
  stubResizeObserver();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/**
 * Four classes covering all four cases `drawableGeometry` distinguishes: two bbox
 * classes (which must collapse to one tool), a polygon, a tag, and a geometry the
 * wire names but no annotation may carry.
 */
const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [
    { name: "vehicle", geometries: ["bbox"], color: "#38bdf8", attributes: [] },
    { name: "pedestrian", geometries: ["bbox"], color: null, attributes: [] },
    { name: "lane", geometries: ["polygon"], color: "#f97316", attributes: [] },
    { name: "daytime", geometries: ["classification_tag"], color: "#a3e635", attributes: [] },
    { name: "kerb", geometries: ["polyline"], color: null, attributes: [] },
  ],
} as unknown as Parameters<typeof toolChoices>[0];

function mount(
  overrides: Partial<Parameters<typeof ToolPalette>[0]> = {},
): JSX.Element {
  return (
    <TooltipProvider>
      <ToolPalette
        schema={SCHEMA}
        tool="select"
        activeClass={null}
        onActivateClass={vi.fn()}
        onActivateTool={vi.fn()}
        onToggleHelp={vi.fn()}
        hand={{ active: false, onToggle: vi.fn() }}
        {...overrides}
      />
    </TooltipProvider>
  );
}

describe("the tools a schema can reach", () => {
  it("offers select, plus one button per distinct drawable geometry", () => {
    render(mount());

    expect(screen.getByTestId("tool-select")).toBeTruthy();
    expect(screen.getByTestId("tool-bbox")).toBeTruthy();
    expect(screen.getByTestId("tool-polygon")).toBeTruthy();
    expect(screen.getByTestId("tool-help")).toBeTruthy();
  });

  it("collapses two classes of the same geometry into one tool", () => {
    // `vehicle` and `pedestrian` are both bbox. A strip listing a button each
    // would be a class palette wearing a tool strip's clothes — that is the
    // Labels tab's job, and it lists all five.
    expect(screen.queryAllByTestId("tool-bbox")).toHaveLength(0);
    render(mount());
    expect(screen.getAllByTestId("tool-bbox")).toHaveLength(1);
  });

  it("gives a classification tag no canvas tool at all", () => {
    render(mount());

    // `drawableGeometry` answers `null`, and unlike `polyline` it always will:
    // there is nothing to draw, because the label is about the whole image. The
    // Labels tab is where it is toggled, so a strip button would be a second
    // spelling of a control that exists elsewhere.
    expect(screen.queryByTestId("tool-classification_tag")).toBeNull();
  });

  it("offers polyline as a live tool, and it activates its class (#342)", () => {
    // It spent one release as the strip's worked example of not-yet-drawable —
    // disabled, carrying its own reason. The tool exists, so the button is
    // live and the sentence is gone. Both halves are asserted, because a button
    // that merely stopped being disabled while still activating nothing would
    // leave the canvas inert with a lane class held.
    const onActivateClass = vi.fn();
    render(mount({ onActivateClass }));

    const button = screen.getByTestId("tool-polyline");
    expect(button.getAttribute("aria-disabled")).toBeNull();
    fireEvent.click(button);

    expect(onActivateClass).toHaveBeenCalledWith("kerb");
  });

  it("keeps every tool on the strip whichever class is held, so arming one never hides another", () => {
    const schema = {
      ...SCHEMA,
      classes: [...SCHEMA.classes, { name: "crate", geometries: ["obb"], color: null, attributes: [] }],
    } as unknown as Parameters<typeof toolChoices>[0];
    for (const held of [null, "crate", ...SCHEMA.classes.map((one) => one.name)]) {
      const { unmount } = render(mount({ schema, activeClass: held }));
      for (const tool of ["select", "bbox", "polygon", "polyline", "obb"]) expect(screen.getByTestId(`tool-${tool}`)).toBeTruthy();
      unmount();
    }
  });

  it("offers a rotated box as its own tool, after the box, and it activates its class", () => {
    const schema = {
      ...SCHEMA,
      classes: [...SCHEMA.classes, { name: "crate", geometries: ["obb"], color: null, attributes: [] }],
    } as unknown as Parameters<typeof toolChoices>[0];
    expect(toolChoices(schema).map((choice) => choice.tool)).toEqual(["select", "bbox", "polygon", "polyline", "obb"]);
    const onActivateClass = vi.fn();
    render(mount({ schema, onActivateClass }));
    fireEvent.click(screen.getByTestId("tool-obb"));
    expect(onActivateClass).toHaveBeenCalledWith("crate");
  });

  it("has no unavailable choice for a schema declaring nothing undrawable", () => {
    const choices = toolChoices(SCHEMA);
    expect(choices.filter((choice) => choice.unavailable !== null)).toEqual([]);
  });

  describe("a schema declaring a mask", () => {
    const WITH_MASK = {
      ...SCHEMA,
      classes: [
        ...SCHEMA.classes,
        { name: "road", geometries: ["mask"], color: null, attributes: [] },
      ],
    } as typeof SCHEMA;

    it("gets a live brush for the mask class, after the shape tools", () => {
      const choices = toolChoices(WITH_MASK);
      expect(choices.filter((choice) => choice.unavailable !== null)).toEqual([]);
      expect(choices.at(-1)).toMatchObject({ tool: "mask", label: "Mask", labelClass: "road", unavailable: null });
      expect(choices.map((choice) => choice.tool)).toEqual(["select", "bbox", "polygon", "polyline", "mask"]);
    });

    it("arms the mask class when pressed", () => {
      const onActivateClass = vi.fn();
      render(mount({ schema: WITH_MASK, onActivateClass }));

      const button = screen.getByTestId("tool-mask");
      expect(button.getAttribute("aria-disabled")).toBeNull();
      fireEvent.click(button);
      expect(onActivateClass).toHaveBeenCalledWith("road");
    });
  });

  it("gives a schema declaring keypoints a live keypoints tool that arms the pose class", () => {
    const withPose = {
      ...SCHEMA,
      classes: [...SCHEMA.classes, { name: "face", geometries: ["keypoints"], color: null, attributes: [] }],
    } as typeof SCHEMA;
    const onActivateClass = vi.fn();
    render(mount({ schema: withPose, onActivateClass }));

    expect(toolChoices(withPose).filter((choice) => choice.unavailable !== null)).toEqual([]);
    expect(toolChoices(withPose).at(-1)).toMatchObject({ tool: "keypoints", label: "Keypoints", labelClass: "face", unavailable: null });
    const button = screen.getByTestId("tool-keypoints");
    expect(button.getAttribute("aria-disabled")).toBeNull();
    fireEvent.click(button);
    expect(onActivateClass).toHaveBeenCalledWith("face");
  });

  it("names each geometry's first declaring class, in authored order", () => {
    // The activated class is what makes the tool derive; `pedestrian` declaring
    // bbox second must not be what the box button reaches for, because the digit
    // row is bound in the same order.
    const choices = toolChoices(SCHEMA);
    expect(choices.map((choice) => choice.tool)).toEqual([
      "select",
      "bbox",
      "polygon",
      "polyline",
    ]);
    expect(choices.map((choice) => choice.labelClass)).toEqual([
      null,
      "vehicle",
      "lane",
      "kerb",
    ]);
  });

  describe("a class that accepts more than one shape (#584)", () => {
    /** One class, two shapes — the whole point of a geometry set. */
    const BOTH = {
      ...SCHEMA,
      classes: [
        { name: "sign", geometries: ["bbox", "polygon"], color: "#38bdf8", attributes: [] },
        { name: "kerb", geometries: ["polyline"], color: null, attributes: [] },
      ],
    } as typeof SCHEMA;

    it("offers both of the held class's shapes, and keeps the other classes' shapes, which arm their class", () => {
      const onActivateClass = vi.fn();
      render(mount({ schema: BOTH, activeClass: "sign", tool: "bbox", onActivateClass }));

      expect(screen.getByTestId("tool-bbox")).toBeTruthy();
      expect(screen.getByTestId("tool-polygon")).toBeTruthy();
      // `kerb`'s shape stays on the strip; this class cannot draw it, so pressing it arms `kerb`.
      fireEvent.click(screen.getByTestId("tool-polyline"));
      expect(onActivateClass).toHaveBeenCalledWith("kerb");
    });

    it("changes only the tool when the held class already accepts the shape", () => {
      // **The retarget guard.** Pressing polygon here means "draw this class as a
      // polygon", not "switch to whatever class declares polygon first". A strip
      // that re-armed the geometry's first declaring class would silently move
      // somebody's labels to a different class than the one they had selected —
      // and with a two-shape class there is no visible tell that it happened.
      const onActivateClass = vi.fn();
      const onActivateTool = vi.fn();
      render(
        mount({ schema: BOTH, activeClass: "sign", tool: "bbox", onActivateClass, onActivateTool }),
      );

      fireEvent.click(screen.getByTestId("tool-polygon"));

      expect(onActivateTool).toHaveBeenCalledWith("polygon");
      expect(onActivateClass).not.toHaveBeenCalled();
    });

    it("moves the class when the held one cannot draw the shape pressed", () => {
      // The other direction of the same site, which a single-direction mutation
      // leaves green: with no class held, nothing accepts the tool, so the press
      // has to arm the class that declares it.
      const onActivateClass = vi.fn();
      const onActivateTool = vi.fn();
      render(
        mount({ schema: BOTH, activeClass: null, tool: "select", onActivateClass, onActivateTool }),
      );

      fireEvent.click(screen.getByTestId("tool-polyline"));

      expect(onActivateTool).toHaveBeenCalledWith("polyline");
      expect(onActivateClass).toHaveBeenCalledWith("kerb");
    });
  });

  it("offers no polyline button at all when the schema declares no lane class", () => {
    // The affordance is about *this* schema. A strip advertising a geometry
    // nobody declared would be a roadmap, not a tool strip.
    const noLanes = {
      ...SCHEMA,
      classes: SCHEMA.classes.filter((declared) => !declared.geometries.includes("polyline")),
    } as typeof SCHEMA;
    render(mount({ schema: noLanes }));

    expect(screen.queryByTestId("tool-polyline")).toBeNull();
  });

  it("carries the digit the engine actually binds, and V for select", () => {
    // Digit N is palette row N. Printing v1's "B"/"P" would be printing
    // a key that does nothing in this build.
    const choices = toolChoices(SCHEMA);
    expect(choices.find((choice) => choice.tool === "select")?.hotkey).toBe("V");
    expect(choices.find((choice) => choice.tool === "bbox")?.hotkey).toBe("1");
    expect(choices.find((choice) => choice.tool === "polygon")?.hotkey).toBe("3");
  });

  it("shows only select when no class draws anything", () => {
    const tagsOnly = {
      ...SCHEMA,
      classes: [{ name: "daytime", geometries: ["classification_tag"], color: null, attributes: [] }],
    } as unknown as typeof SCHEMA;

    render(mount({ schema: tagsOnly }));
    expect(screen.getByTestId("tool-select")).toBeTruthy();
    expect(screen.queryByTestId("tool-bbox")).toBeNull();
    expect(screen.queryByTestId("tool-polygon")).toBeNull();
  });
});

describe("the derived tool is reported, never stored", () => {
  it("lights the button matching the tool it was handed", () => {
    render(mount({ tool: "polygon" }));

    expect(screen.getByTestId("tool-polygon").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("tool-select").getAttribute("data-active")).toBe("false");
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("false");
  });

  it("states the active tool to assistive technology as well as to the eye", () => {
    render(mount({ tool: "bbox" }));
    expect(screen.getByTestId("tool-bbox").getAttribute("aria-pressed")).toBe("true");
  });
});

describe("a press moves the active class", () => {
  it("activates the class that derives the tool asked for", async () => {
    const onActivateClass = vi.fn();
    render(mount({ tool: "select", onActivateClass }));

    await userEvent.click(screen.getByTestId("tool-bbox"));
    expect(onActivateClass).toHaveBeenCalledWith("vehicle");
  });

  it("returns to select mode with a null class", async () => {
    const onActivateClass = vi.fn();
    render(mount({ tool: "bbox", onActivateClass }));

    await userEvent.click(screen.getByTestId("tool-select"));
    expect(onActivateClass).toHaveBeenCalledWith(null);
  });

  it("emits nothing when the pressed tool is already the active one", async () => {
    // The trap this guards: with `pedestrian` held, the box button is lit, and
    // re-pointing the class at `vehicle` would silently change what the next
    // shape is labelled without changing the tool.
    const onActivateClass = vi.fn();
    render(mount({ tool: "bbox", onActivateClass }));

    await userEvent.click(screen.getByTestId("tool-bbox"));
    expect(onActivateClass).not.toHaveBeenCalled();
  });

  it("opens the shortcut sheet from the help entry", async () => {
    const onToggleHelp = vi.fn();
    const onActivateClass = vi.fn();
    render(mount({ onToggleHelp, onActivateClass }));

    await userEvent.click(screen.getByTestId("tool-help"));
    expect(onToggleHelp).toHaveBeenCalledTimes(1);
    // Help is not a tool, so it must not disturb the class.
    expect(onActivateClass).not.toHaveBeenCalled();
  });
});

describe("the canvas keeps the focus", () => {
  it("refuses the focus move a mousedown would otherwise make", async () => {
    render(mount());

    // `AnnotatorCanvas` reads the keyboard off its own root, so a button that
    // took the focus would leave every chord dead until the user clicked back on
    // the picture. `mousedown` is where the browser moves focus.
    // Listened for on `document`, not on the button: React 19 delegates to the
    // render root, so a listener on the target itself runs *before* the handler
    // it is meant to observe and would report `false` however the component
    // behaved. The assertion has to sit outside the root to see the answer.
    const seen: boolean[] = [];
    const watch = (event: MouseEvent): void => void seen.push(event.defaultPrevented);
    document.addEventListener("mousedown", watch);
    try {
      await userEvent.click(screen.getByTestId("tool-bbox"));
    } finally {
      document.removeEventListener("mousedown", watch);
    }

    expect(seen).toEqual([true]);
  });
});

describe("adding a class is the panel's, not the rail's", () => {
  it("offers no add-class button on the strip at all", () => {
    // The rail picks how to draw; a class is added from the panel's class
    // region (`class-add`), where the classes are. The prop that used to put a
    // `+` here is gone, so no host can bring it back by accident.
    render(mount({ suggest: { active: false, onToggle: vi.fn() } }));

    expect(screen.queryByTestId("tool-add-class")).toBeNull();
  });
});

describe("hiding every object, from the strip's foot", () => {
  it("is absent where the host has no objects to hide", () => {
    render(mount());

    expect(screen.queryByTestId("tool-visibility")).toBeNull();
  });

  it("sits above the help, out of the tools' run, and asks the host to toggle", async () => {
    const onToggle = vi.fn();
    render(mount({ visibility: { allHidden: false, empty: false, onToggle } }));

    const strip = screen.getByTestId("tool-palette");
    const order = [...strip.querySelectorAll("[data-testid^='tool-']")].map((node) =>
      node.getAttribute("data-testid"),
    );
    expect(order.slice(-2)).toEqual(["tool-visibility", "tool-help"]);

    const button = screen.getByTestId("tool-visibility");
    expect(button.getAttribute("aria-label")).toBe("Hide all objects");
    expect(button.getAttribute("aria-pressed")).toBe("false");
    await userEvent.click(button);

    expect(onToggle).toHaveBeenCalledTimes(1);
    // The canvas keeps the keyboard, as it does for every button on the strip.
    expect(document.activeElement).not.toBe(button);
  });

  it("reads as pressed, and offers to show them, once all are hidden", () => {
    render(mount({ visibility: { allHidden: true, empty: false, onToggle: vi.fn() } }));

    const button = screen.getByTestId("tool-visibility");
    expect(button.getAttribute("aria-pressed")).toBe("true");
    expect(button.getAttribute("aria-label")).toBe("Show all objects");
  });

  it("is disabled with its reason on a frame with nothing on it", async () => {
    const onToggle = vi.fn();
    render(mount({ visibility: { allHidden: false, empty: true, onToggle } }));

    const button = screen.getByTestId("tool-visibility");
    expect(button.getAttribute("aria-disabled")).toBe("true");
    expect(button.getAttribute("aria-label")).toBe("No objects to hide");
    await userEvent.click(button);
    expect(onToggle).not.toHaveBeenCalled();
  });

  it("stays for a viewer — hiding objects is looking, not drawing", () => {
    render(mount({ readOnly: true, visibility: { allHidden: false, empty: false, onToggle: vi.fn() } }));

    expect(screen.getByTestId("tool-visibility")).toBeTruthy();
  });
});

describe("the suggest tool (#424)", () => {
  it("is absent without the prop — a host with no model behind it renders none", () => {
    render(mount());
    expect(screen.queryByTestId("tool-suggest")).toBeNull();
  });

  it("is offered when the schema declares a class that can hold the answer", () => {
    render(mount({ suggest: { active: false, onToggle: vi.fn() } }));
    expect(screen.getByTestId("tool-suggest")).toBeTruthy();
    expect(screen.getByTestId("tool-suggest").getAttribute("aria-label")).toBe("Suggest (S)");
  });

  it("is hidden, not disabled, on a schema no class of which could hold one", () => {
    // D3's third case. A disabled sparkle here would be promising a capability
    // that does not apply to this project rather than one that is coming — which
    // is the distinction `PENDING_TOOLS` exists for and this is not.
    const tagsOnly = {
      ...(SCHEMA as unknown as { classes: unknown[] }),
      classes: [
        { name: "daytime", geometries: ["classification_tag"], color: null, attributes: [] },
        { name: "kerb", geometries: ["polyline"], color: null, attributes: [] },
      ],
    } as unknown as Parameters<typeof toolChoices>[0];
    render(mount({ schema: tagsOnly, suggest: { active: false, onToggle: vi.fn() } }));
    expect(screen.queryByTestId("tool-suggest")).toBeNull();
  });

  it("is lit from the host's mode rather than from the derived tool", () => {
    // The one control on this strip whose `active` is not `tool === choice.tool`:
    // suggest is a mode held beside the class, and the class still derives `bbox`.
    render(mount({ tool: "bbox", suggest: { active: true, onToggle: vi.fn() } }));
    expect(screen.getByTestId("tool-suggest").getAttribute("data-active")).toBe("true");
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("true");
  });

  it("toggles on a press, and does not move the active class itself", async () => {
    const onToggle = vi.fn();
    const onActivateClass = vi.fn();
    render(mount({ onActivateClass, suggest: { active: false, onToggle } }));
    await userEvent.click(screen.getByTestId("tool-suggest"));
    expect(onToggle).toHaveBeenCalledTimes(1);
    // Arming *does* activate a class — but that is the page's decision, made from
    // `suggestClassFor`, not this strip reaching for one.
    expect(onActivateClass).not.toHaveBeenCalled();
  });

  it("keeps the canvas's focus, like every other button here", () => {
    render(mount({ suggest: { active: false, onToggle: vi.fn() } }));
    const press = fireEvent.mouseDown(screen.getByTestId("tool-suggest"));
    expect(press).toBe(false);
  });

  /**
   * The class half of what the schema check is the project half of.
   *
   * Hidden is for a schema that could never hold an answer; dimmed-with-reason is
   * for a class that cannot hold one *right now*, because that comes back the
   * moment the active class moves.
   */
  it("is dimmed with its reason, not hidden, while the held class can hold nothing", async () => {
    const onToggle = vi.fn();
    render(
      mount({
        suggest: {
          active: true,
          onToggle,
          unavailable: "Suggest is on, but “kerb” cannot hold a suggested shape",
        },
      }),
    );

    const button = screen.getByTestId("tool-suggest");
    expect(button.getAttribute("aria-disabled")).toBe("true");
    // The reason replaces the name, because the tooltip is where a refusal is
    // readable — a dimmed button still labelled "Suggest (S)" is the bare
    // disabled state principle 9 names.
    expect(button.getAttribute("aria-label")).toContain("kerb");
    // Lit and dimmed at once, both true: the tool is armed, and it cannot act.
    expect(button.getAttribute("data-active")).toBe("true");

    await userEvent.click(button);
    expect(onToggle).not.toHaveBeenCalled();
  });

  it("is an ordinary button again when the reason is absent or null", () => {
    render(mount({ suggest: { active: true, onToggle: vi.fn(), unavailable: null } }));
    expect(screen.getByTestId("tool-suggest").getAttribute("aria-disabled")).toBeNull();
    expect(screen.getByTestId("tool-suggest").getAttribute("aria-label")).toBe("Suggest (S)");
  });
});

describe("the hand is the one button here that is not about the schema (#576)", () => {
  it("is offered on a schema that declares nothing drawable at all", () => {
    // Every other control on the strip answers a question about the schema. This
    // one answers a question about the device — a trackpad, a pen and a finger
    // have no second mouse button, which is the only spelling a pan used to have
    // — so a tag-only project gets it exactly as a bbox project does.
    const tagsOnly = {
      ...SCHEMA,
      classes: [SCHEMA.classes[3]],
    } as unknown as Parameters<typeof toolChoices>[0];
    render(mount({ schema: tagsOnly }));

    expect(screen.getByTestId("tool-hand")).toBeTruthy();
    expect(screen.queryByTestId("tool-bbox")).toBeNull();
    expect(screen.queryByTestId("tool-polygon")).toBeNull();
  });

  it("names its chord, and lights up when the host says it is on", () => {
    const { rerender } = render(mount());
    expect(screen.getByTestId("tool-hand").getAttribute("aria-label")).toBe("Hand (H)");
    expect(screen.getByTestId("tool-hand").getAttribute("data-active")).toBe("false");

    rerender(mount({ hand: { active: true, onToggle: vi.fn() } }));
    expect(screen.getByTestId("tool-hand").getAttribute("data-active")).toBe("true");
  });

  it("asks the host to toggle rather than holding the mode itself", () => {
    const onToggle = vi.fn();
    render(mount({ hand: { active: false, onToggle } }));

    fireEvent.click(screen.getByTestId("tool-hand"));

    expect(onToggle).toHaveBeenCalledTimes(1);
  });

  it("takes the lit state off the derived tool while it is on", () => {
    // The bug this is here for: the hand is a mode beside the derived tool
    // rather than one of its values, so the strip lit both and two buttons
    // claimed to be on at once. The canvas answers a primary press with a pan
    // before the machine ever hears it, so the derived tool cannot act while the
    // hand is up — and a lit button for a tool that does nothing is the lie.
    const { rerender } = render(mount({ tool: "bbox" }));
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("true");

    rerender(mount({ tool: "bbox", hand: { active: true, onToggle: vi.fn() } }));
    expect(screen.getByTestId("tool-bbox").getAttribute("data-active")).toBe("false");
    expect(screen.getByTestId("tool-hand").getAttribute("data-active")).toBe("true");
  });

  it("is put down by a press on the tool that is already derived", () => {
    // The bug the first cut of this shipped: a press whose tool has not moved is
    // a no-op, so on a page sitting in `select` — which is where every frame
    // opens — the Select button could not put the hand down, and the only way
    // back was to arm some other tool first.
    const onToggle = vi.fn();
    const onActivateClass = vi.fn();
    render(mount({ tool: "select", hand: { active: true, onToggle }, onActivateClass }));

    fireEvent.click(screen.getByTestId("tool-select"));

    expect(onToggle).toHaveBeenCalledTimes(1);
    // And the class does not move, which is what the no-op rule was protecting:
    // a schema with two bbox classes must not silently re-point at the other one.
    expect(onActivateClass).not.toHaveBeenCalled();
  });

  it("leaves the suggest tool lit, because that one is legitimately on beside a tool", () => {
    // Not in the exclusive group: suggest is a mode over the class it borrows, and
    // dimming it under the hand would make a press that turns it *off* look like
    // one that turns it on.
    const armed = { active: true, onToggle: vi.fn(), unavailable: null };
    render(mount({ suggest: armed, hand: { active: true, onToggle: vi.fn() } }));

    expect(screen.getByTestId("tool-suggest").getAttribute("data-active")).toBe("true");
  });

  it("is the last of the drawing tools, after the shapes, with the hand beside Select", () => {
    // Order, asserted because it is the half a `getByTestId` cannot see. The rail
    // reads as runs: moving about (Select, Hand), drawing (the shapes, then
    // Suggest), and the foot.
    render(mount({ suggest: { active: false, onToggle: vi.fn() } }));

    const strip = screen.getByTestId("tool-palette");
    const order = [...strip.querySelectorAll("[data-testid^='tool-']")].map((node) =>
      node.getAttribute("data-testid"),
    );

    expect(order).toEqual(["tool-select", "tool-hand", "tool-bbox", "tool-polygon", "tool-polyline", "tool-suggest", "tool-help"]);
  });
});

describe("a viewer gets the strip, carrying only what does not draw (#576)", () => {
  it("keeps the hand and the shortcut sheet", () => {
    render(mount({ readOnly: true }));

    expect(screen.getByTestId("tool-hand")).toBeTruthy();
    expect(screen.getByTestId("tool-help")).toBeTruthy();
  });

  it("drops every control that draws or steps the command log", () => {
    render(
      mount({
        readOnly: true,
        suggest: { active: false, onToggle: vi.fn(), unavailable: null },
        history: { canUndo: true, canRedo: true, onUndo: vi.fn(), onRedo: vi.fn() },
      }),
    );

    // Every one of these is offered by the same mount without `readOnly`, which
    // is what the tests above assert — so their absence here is the flag doing
    // the work and not a prop nobody passed.
    for (const testId of [
      "tool-select",
      "tool-bbox",
      "tool-polygon",
      "tool-polyline",
      "tool-suggest",
      "tool-undo",
      "tool-redo",
    ]) {
      expect(screen.queryByTestId(testId)).toBeNull();
    }
  });
});

describe("the rail's runs and its lit tool", () => {
  it("orders moving, drawing, the frame and the foot, the pose tool among the shapes", () => {
    const pose = {
      ...SCHEMA,
      classes: [...SCHEMA.classes, { name: "walker", geometries: ["keypoints"], color: null, attributes: [] }],
    } as unknown as Parameters<typeof toolChoices>[0];
    render(
      mount({
        schema: pose,
        layout: "rail",
        suggest: { active: false, onToggle: vi.fn() },
        tags: { open: false, onToggle: vi.fn() },
        tracks: { open: false, onToggle: vi.fn() },
        visibility: { allHidden: false, empty: false, onToggle: vi.fn() },
      }),
    );

    const order = [...screen.getByTestId("tool-palette").querySelectorAll("[data-testid^='tool-']")].map((node) =>
      node.getAttribute("data-testid"),
    );
    expect(order).toEqual([
      "tool-select",
      "tool-hand",
      "tool-bbox",
      "tool-polygon",
      "tool-polyline",
      "tool-keypoints",
      "tool-suggest",
      "tool-tags",
      "tool-tracks",
      "tool-visibility",
      "tool-help",
    ]);
  });

  it("marks the tool in hand with an edge as well as a tint, and an open popover with the tint alone", () => {
    render(mount({ layout: "rail", tool: "bbox", activeClass: "vehicle", tags: { open: true, onToggle: vi.fn() } }));

    expect(screen.getByTestId("tool-bbox").querySelector("[data-part='lit-edge']")).not.toBeNull();
    expect(screen.getByTestId("tool-select").querySelector("[data-part='lit-edge']")).toBeNull();
    expect(screen.getByTestId("tool-tags").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId("tool-tags").querySelector("[data-part='lit-edge']")).toBeNull();
  });

  it("moves the edge to the hand while it is up", () => {
    render(mount({ layout: "rail", tool: "bbox", activeClass: "vehicle", hand: { active: true, onToggle: vi.fn() } }));

    expect(screen.getByTestId("tool-hand").querySelector("[data-part='lit-edge']")).not.toBeNull();
    expect(screen.getByTestId("tool-bbox").querySelector("[data-part='lit-edge']")).toBeNull();
  });

  it("gives the edge to Suggest while it is armed, and leaves the shape it asks for the tint alone", () => {
    render(
      mount({
        layout: "rail",
        tool: "bbox",
        activeClass: "vehicle",
        suggest: { active: true, onToggle: vi.fn(), unavailable: null },
      }),
    );

    const edges = screen.getByTestId("tool-palette").querySelectorAll("[data-part='lit-edge']");
    expect(edges).toHaveLength(1);
    expect(screen.getByTestId("tool-suggest").contains(edges[0] ?? null)).toBe(true);
    expect(screen.getByTestId("tool-bbox").getAttribute("aria-pressed")).toBe("true");
  });

  it("names a shape's key and the class it draws with in its tooltip", async () => {
    const user = userEvent.setup();
    render(mount({ layout: "rail" }));

    await user.hover(screen.getByTestId("tool-polygon"));
    const tip = await screen.findByRole("tooltip");
    expect(tip.textContent).toContain("Polygon");
    expect(tip.textContent).toContain("3");
    expect(tip.textContent).toContain("Draws lane");
  });
});

describe("the draw-over toggle (#1658)", () => {
  const off = (): { active: boolean; onToggle: () => void } => ({ active: false, onToggle: vi.fn() });

  it("is absent under Select, where a press never draws", () => {
    render(mount({ drawOver: off() }));
    expect(screen.queryByTestId("tool-draw-over")).toBeNull();
  });

  it("appears with a drawing tool, named with its Shift shortcut and unpressed", () => {
    render(mount({ tool: "bbox", activeClass: "vehicle", drawOver: off() }));
    const toggle = screen.getByTestId("tool-draw-over");
    expect(toggle.getAttribute("aria-label")).toBe("Draw over annotations (hold Shift)");
    expect(toggle.getAttribute("aria-pressed")).toBe("false");
  });

  it("appears while Suggest is armed even under Select", () => {
    render(mount({ suggest: { active: true, onToggle: vi.fn() }, drawOver: off() }));
    expect(screen.getByTestId("tool-draw-over")).toBeTruthy();
  });

  it("reports the press and reads pressed when the host turns it on", () => {
    const onToggle = vi.fn();
    const { rerender } = render(mount({ tool: "polygon", activeClass: "lane", drawOver: { active: false, onToggle } }));
    fireEvent.click(screen.getByTestId("tool-draw-over"));
    expect(onToggle).toHaveBeenCalledTimes(1);

    rerender(mount({ tool: "polygon", activeClass: "lane", drawOver: { active: true, onToggle } }));
    expect(screen.getByTestId("tool-draw-over").getAttribute("aria-pressed")).toBe("true");
  });

  it("is absent for a viewer, with the other drawing controls", () => {
    render(mount({ tool: "bbox", activeClass: "vehicle", readOnly: true, drawOver: off() }));
    expect(screen.queryByTestId("tool-draw-over")).toBeNull();
  });
});
