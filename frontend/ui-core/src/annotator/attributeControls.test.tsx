/**
 * Per-object attribute editing, driven through the panel against a real store.
 *
 * A row says its values as chips and carries an edit button; the button opens the
 * attributes form beside the panel. The controls report a change; the panel turns it
 * into `replaceAnnotationCommand`. So what is worth asserting is the whole road — a
 * press in the form lands in the document as one history entry — and that is only
 * visible through the panel. The pure helpers the row and the controls share are
 * pinned on their own first.
 */

import {
  AnnotatorStore,
  documentFromWire,
  replaceAnnotationCommand,
  clearSelection,
  selectOnly,
  type Annotation,
  type LabelClass,
} from "@visionset/annotator";
import { render, screen, waitFor, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { AnnotatorPanel } from "./AnnotatorPanel";
import { attributeChips, booleanWord, chipText, missingRequired, rowChips, segmentable, withAttribute } from "./attributes";
import { TooltipProvider } from "@robomous/ui-core";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { openRowMenu } from "../testing/rowMenu";

const CAR = {
  name: "car",
  geometries: ["bbox"],
  color: "#38bdf8",
  attributes: [
    { name: "colour", kind: "select", required: true, options: ["red", "blue", "green"], default: null },
    {
      name: "make",
      kind: "select",
      required: false,
      options: ["audi", "bmw", "fiat", "ford", "kia", "seat"],
      default: null,
    },
    { name: "doors", kind: "number", required: false, options: null, default: null },
    { name: "plate", kind: "string", required: false, options: null, default: null },
    { name: "occluded", kind: "boolean", required: false, options: null, default: false },
    { name: "parked", kind: "boolean", required: true, options: null, default: null },
  ],
};

/** Three options, but one too long to read whole as a third of the form: a dropdown. */
const BUS = {
  name: "bus",
  geometries: ["bbox", "polygon"],
  color: "#f97316",
  attributes: [
    { name: "route", kind: "select", required: false, options: ["express", "night service", "local"], default: null },
  ],
};

const SCHEMA = {
  project_id: "11111111-1111-4111-8111-111111111111",
  version: 1,
  classes: [
    CAR,
    BUS,
    { name: "tree", geometries: ["bbox"], color: null, attributes: [] },
  ],
};

function annotation(id: string, labelClass: string, attributes: Record<string, unknown> = {}): unknown {
  return {
    id,
    asset_id: "asset-1",
    label_class: labelClass,
    schema_version: 1,
    geometry: { type: "bbox", x: 10, y: 10, width: 20, height: 20 },
    attributes,
    provenance: "human",
    model_ref: null,
    confidence: null,
    job_id: null,
    inference: null,
  };
}

function storeWith(annotations: readonly unknown[]): AnnotatorStore {
  return new AnnotatorStore(
    documentFromWire({ asset: { id: "asset-1", width: 100, height: 100 }, schema: SCHEMA, annotations }),
  );
}

function mount(
  store: AnnotatorStore,
  overrides: Partial<Parameters<typeof AnnotatorPanel>[0]> = {},
): JSX.Element {
  return (
    <TooltipProvider>
      <AnnotatorPanel
        store={store}
        hiddenIds={new Set()}
        onHiddenChange={vi.fn()}
        activeClass={null}
        onActivateClass={vi.fn()}
        {...overrides}
      />
    </TooltipProvider>
  );
}

/** A store holding one car, selected, and the panel showing it — its attributes form still shut. */
function renderedCar(attributes: Record<string, unknown> = {}, readOnly = false): AnnotatorStore {
  const store = storeWith([annotation("a", "car", attributes), annotation("t", "car", {})]);
  store.select(selectOnly("a"));
  render(mount(store, { readOnly }));
  return store;
}

/** The same, with the form open, as a press on the row's edit button leaves it. */
async function selectedCar(attributes: Record<string, unknown> = {}, readOnly = false): Promise<AnnotatorStore> {
  const store = renderedCar(attributes, readOnly);
  await userEvent.click(screen.getByTestId("object-attributes-0"));
  await screen.findByTestId("object-attributes-form");
  return store;
}

function attributes(store: AnnotatorStore, id = "a"): Readonly<Record<string, unknown>> {
  return store.document.annotations.get(id)?.attributes ?? {};
}

beforeEach(() => {
  stubResizeObserver();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("the helpers the row and the controls share", () => {
  const declared = documentFromWire({
    asset: { id: "asset-1", width: 100, height: 100 },
    schema: SCHEMA,
    annotations: [],
  }).schema.classes[0] as LabelClass;
  const base = (attrs: Record<string, unknown>): Annotation =>
    ({ ...(annotation("a", "car") as object), attributes: attrs }) as unknown as Annotation;

  it("sets and removes one key, and hands back the same object for no change", () => {
    const one = base({ colour: "red" });
    expect(withAttribute(one, "colour", "red")).toBe(one);
    expect(withAttribute(one, "plate", null)).toBe(one);
    expect(withAttribute(one, "colour", "blue").attributes).toEqual({ colour: "blue" });
    expect(withAttribute(one, "colour", null).attributes).toEqual({});
    // Never mutated in place: undo holds the old one.
    expect(one.attributes).toEqual({ colour: "red" });
  });

  it("says values as chips in declared order: a select's value, a true boolean's name, a number's and a string's with its name", () => {
    expect(
      attributeChips(base({ parked: true, plate: "AB-12", colour: "red", occluded: false, doors: 4 }), declared),
    ).toEqual([
      { key: "colour", text: "red" },
      { key: "doors", name: "doors", text: "4", full: "4" },
      { key: "plate", name: "plate", text: "AB-12", full: "AB-12" },
      { key: "parked", text: "parked" },
    ]);
    expect(attributeChips(base({}), declared)).toEqual([]);
    // An empty string is no answer, so it is no chip.
    expect(attributeChips(base({ plate: "" }), declared)).toEqual([]);
  });

  it("leads a row's chips with its shape only where the class accepts more than one", () => {
    const schema = documentFromWire({
      asset: { id: "asset-1", width: 100, height: 100 },
      schema: SCHEMA,
      annotations: [],
    }).schema;
    const bus = schema.classes[1] as LabelClass;
    expect(rowChips(base({}), declared)).toEqual([]);
    expect(rowChips(base({}), bus).map((chip) => chip.text)).toEqual(["box"]);
  });

  it("shortens free text at a word and never inside one", () => {
    expect(chipText("short")).toBe("short");
    expect(chipText("hi-vis jacket and a long umbrella")).toBe("hi-vis jacket and\u2026");
    // One long word has no boundary to cut at, so it is kept whole.
    expect(chipText("supercalifragilisticexpialidocious")).toBe("supercalifragilisticexpialidocious\u2026");
  });

  it("shows a select as segments only when it has at most three options that each fit whole", () => {
    expect(segmentable(["red", "blue", "green"])).toBe(true);
    expect(segmentable(["toward camera", "away", "sideways"])).toBe(false);
    expect(segmentable(["a", "b", "c", "d"])).toBe(false);
    expect(segmentable([])).toBe(true);
  });

  it("says a boolean in words: an off switch is an answer, an absent key is not", () => {
    expect(booleanWord(true)).toBe("Yes");
    expect(booleanWord(false)).toBe("No");
    expect(booleanWord(undefined)).toBe("Not set");
  });

  it("reads missing as the kernel does — no key — so false answers a required boolean", () => {
    expect(missingRequired(base({}), declared).map((one) => one.name)).toEqual(["colour", "parked"]);
    expect(missingRequired(base({ colour: "red", parked: false }), declared)).toEqual([]);
  });
});

describe("a row's values", () => {
  it("are whole chips on the row itself, without opening anything", () => {
    const store = storeWith([annotation("a", "car", { colour: "red", parked: true, occluded: false, doors: 4 })]);
    render(mount(store));
    const summary = screen.getByTestId("object-summary-0");
    expect(within(summary).getByTestId("value-chip-colour").textContent).toBe("red");
    expect(within(summary).getByTestId("value-chip-doors").textContent).toBe("doors4");
    expect(within(summary).getByTestId("value-chip-parked").textContent).toBe("parked");
    // False says nothing.
    expect(within(summary).queryByTestId("value-chip-occluded")).toBeNull();
    expect(screen.queryByTestId("object-attributes-form")).toBeNull();
  });

  it("has no summary at all for an object with nothing to say", () => {
    render(mount(storeWith([annotation("t", "tree")])));
    expect(screen.queryByTestId("object-summary-0")).toBeNull();
  });

  it("shortens a long free-text value and keeps all of it in the chip's title", () => {
    const store = storeWith([annotation("a", "car", { plate: "hi-vis jacket and a long umbrella" })]);
    render(mount(store));
    const chip = screen.getByTestId("value-chip-plate");
    expect(chip.textContent).toBe("platehi-vis jacket and\u2026");
    expect(chip.getAttribute("title")).toBe("hi-vis jacket and a long umbrella");
  });

  it("folds everything past four into +n, and the tooltip names the rest", async () => {
    const store = storeWith([
      annotation("a", "car", { colour: "red", make: "kia", doors: 4, plate: "AB-12", occluded: true, parked: true }),
    ]);
    render(mount(store));
    const summary = screen.getByTestId("object-summary-0");
    expect(within(summary).getAllByTestId(/^value-chip-/).length).toBe(4);
    const more = within(summary).getByTestId("value-chips-more");
    expect(more.textContent).toBe("+2");

    await userEvent.hover(more);
    expect((await screen.findAllByText("occluded · parked")).length).toBeGreaterThan(0);
  });
});

describe("where the attributes open", () => {
  it("opens from the row's edit button as a dialog beside the panel, for that object", async () => {
    renderedCar();
    expect(screen.queryByTestId("object-attributes-form")).toBeNull();
    const edit = screen.getByTestId("object-attributes-0");
    expect(edit.getAttribute("aria-label")).toBe("Edit attributes of object 1");
    expect(edit.getAttribute("aria-expanded")).toBe("false");

    await userEvent.click(edit);
    const form = await screen.findByTestId("object-attributes-form");
    expect(form.getAttribute("role")).toBe("dialog");
    expect(form.getAttribute("aria-label")).toBe("Attributes of object 1");
    expect(edit.getAttribute("aria-expanded")).toBe("true");
    // Not under the row: the controls are not inside the panel at all.
    expect(screen.getByTestId("annotator-panel").contains(form)).toBe(false);
    expect(within(form).getByTestId("object-attributes-0-colour")).not.toBeNull();
  });

  it("has no edit button for a class that declares no attributes", () => {
    const store = storeWith([annotation("t", "tree")]);
    store.select(selectOnly("t"));
    render(mount(store));
    expect(screen.queryByTestId("object-attributes-0")).toBeNull();
    // Nothing to expand, so the select button claims no expanded state either.
    expect(screen.getByTestId("object-select-0").hasAttribute("aria-expanded")).toBe(false);
  });

  it("selects an unselected row it was pressed on, and opens that row's attributes", async () => {
    const store = storeWith([annotation("a", "car", { colour: "red" }), annotation("t", "car", { colour: "blue" })]);
    store.select(selectOnly("a"));
    render(mount(store));

    await userEvent.click(screen.getByTestId("object-attributes-1"));
    const form = await screen.findByTestId("object-attributes-form");
    expect(form.getAttribute("aria-label")).toBe("Attributes of object 2");
    expect([...store.getSnapshot().selection]).toEqual(["t"]);
    expect(screen.getByTestId("object-attributes-1-colour-blue").getAttribute("aria-checked")).toBe("true");
  });

  it("moves to another object when that one is selected, and closes when nothing is", async () => {
    const store = await selectedCar({ colour: "red" });
    store.select(selectOnly("t"));
    await waitFor(() =>
      expect(screen.getByTestId("object-attributes-form").getAttribute("aria-label")).toBe("Attributes of object 2"),
    );
    expect(screen.getAllByTestId("object-attributes-form").length).toBe(1);

    store.select(clearSelection());
    await waitFor(() => expect(screen.queryByTestId("object-attributes-form")).toBeNull());
    // Selecting again does not reopen what was put away.
    store.select(selectOnly("a"));
    await screen.findByTestId("object-select-0");
    expect(screen.queryByTestId("object-attributes-form")).toBeNull();
  });

  it("closes when the object's class is changed to one with nothing to edit", async () => {
    const store = await selectedCar();
    const car = store.document.annotations.get("a") as Annotation;
    store.execute(replaceAnnotationCommand({ ...car, label_class: "tree", attributes: {} }));
    await waitFor(() => expect(screen.queryByTestId("object-attributes-form")).toBeNull());
  });

  it("says each missing attribute in the row's dot and counts them in the form's head", async () => {
    await selectedCar();
    const form = screen.getByTestId("object-attributes-form");
    expect(within(form).getByTestId("object-attributes-needed").textContent).toContain("2 needed");
    expect(screen.getByTestId("object-missing-0").getAttribute("aria-label")).toBe("Needs a value: colour, parked");
  });
});

describe("focus and the keyboard", () => {
  it("moves focus into the form on the edit button, and gives it back on Escape", async () => {
    renderedCar();
    const edit = screen.getByTestId("object-attributes-0");
    await userEvent.click(edit);
    const form = await screen.findByTestId("object-attributes-form");
    await waitFor(() => expect(form.contains(document.activeElement)).toBe(true));

    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByTestId("object-attributes-form")).toBeNull());
    expect(document.activeElement).toBe(edit);
  });

  it("closes on its ×, with the focus back on the edit button", async () => {
    await selectedCar();
    const form = screen.getByTestId("object-attributes-form");
    await userEvent.click(within(form).getByTestId("object-attributes-close"));
    await waitFor(() => expect(screen.queryByTestId("object-attributes-form")).toBeNull());
    expect(document.activeElement).toBe(screen.getByTestId("object-attributes-0"));
  });

  it("closes on a second press of the edit button", async () => {
    await selectedCar();
    await userEvent.click(screen.getByTestId("object-attributes-0"));
    await waitFor(() => expect(screen.queryByTestId("object-attributes-form")).toBeNull());
  });

  it("does not take the keyboard when it only followed the selection", async () => {
    const store = await selectedCar();
    screen.getByTestId("object-select-1").focus();
    store.select(selectOnly("t"));
    await screen.findByTestId("object-attributes-1-colour");
    expect(document.activeElement).toBe(screen.getByTestId("object-select-1"));
  });

  it("stays open when the press or the focus goes elsewhere: the canvas is live under it", async () => {
    await selectedCar();
    await userEvent.click(screen.getByTestId("object-filter"));
    expect(screen.getByTestId("object-attributes-form")).not.toBeNull();
  });
});

describe("a select that reads whole as segments", () => {
  it("is a radiogroup named for its attribute", async () => {
    await selectedCar();
    const group = screen.getByRole("radiogroup", { name: "colour" });
    expect(within(group).getAllByRole("radio").map((one) => one.textContent)).toEqual(["red", "blue", "green"]);
  });

  it("sets the value as one undoable edit", async () => {
    const store = await selectedCar();
    await userEvent.click(screen.getByTestId("object-attributes-0-colour-blue"));

    // A loaded annotation carries what it was saved with — defaults are seeded on
    // draw, never on load — so the one key is the one written.
    expect(attributes(store)).toEqual({ colour: "blue" });
    expect(screen.getByTestId("object-attributes-0-colour-blue").getAttribute("aria-checked")).toBe("true");
    expect(store.getSnapshot().undoLabel).toBe("edit car");

    store.undo();
    expect(attributes(store)).toEqual({});
    // One press, one entry: nothing else is left to undo.
    expect(store.canUndo).toBe(false);
  });

  it("clears on a second press of the chosen option, removing the key", async () => {
    const store = await selectedCar({ colour: "red" });
    await userEvent.click(screen.getByTestId("object-attributes-0-colour-red"));
    expect("colour" in attributes(store)).toBe(false);
  });

  it("clears from the × beside it, which exists only once there is a value", async () => {
    const store = await selectedCar({ colour: "green" });
    await userEvent.click(screen.getByTestId("object-attributes-0-colour-clear"));
    expect("colour" in attributes(store)).toBe(false);
    expect(screen.queryByTestId("object-attributes-0-colour-clear")).toBeNull();
  });
});

describe("a select with more options, or one too long to read whole", () => {
  it("is a select with a placeholder, and choosing writes the value", async () => {
    const store = await selectedCar();
    const trigger = screen.getByTestId("object-attributes-0-make");
    expect(trigger.textContent).toContain("Choose");

    await userEvent.click(trigger);
    await userEvent.click(screen.getByRole("option", { name: "kia" }));
    expect(attributes(store)["make"]).toBe("kia");
  });

  it("clears from the button beside it, which exists only once there is a value", async () => {
    const store = await selectedCar({ make: "fiat" });
    await userEvent.click(screen.getByTestId("object-attributes-0-make-clear"));
    expect("make" in attributes(store)).toBe(false);
    expect(screen.queryByTestId("object-attributes-0-make-clear")).toBeNull();
  });

  it("is a dropdown at three options when one of them is longer than eight characters", async () => {
    const store = storeWith([annotation("b", "bus", {})]);
    render(mount(store));
    await userEvent.click(screen.getByTestId("object-attributes-0"));
    await screen.findByTestId("object-attributes-form");
    expect(screen.queryByRole("radiogroup", { name: "route" })).toBeNull();

    await userEvent.click(screen.getByTestId("object-attributes-0-route"));
    await userEvent.click(screen.getByRole("option", { name: "night service" }));
    expect(attributes(store, "b")["route"]).toBe("night service");
  });
});

describe("a boolean", () => {
  it("is a switch that writes true, then false — never removing the key", async () => {
    const store = await selectedCar({ occluded: false });
    const toggle = screen.getByTestId("object-attributes-0-occluded");
    expect(toggle.getAttribute("role")).toBe("switch");
    expect(toggle.getAttribute("aria-checked")).toBe("false");

    await userEvent.click(toggle);
    expect(attributes(store)["occluded"]).toBe(true);
    expect(toggle.getAttribute("aria-checked")).toBe("true");

    await userEvent.click(toggle);
    expect(attributes(store)["occluded"]).toBe(false);
    expect("occluded" in attributes(store)).toBe(true);
  });

  it("says Not set for an absent key, and No — an answer — for false", async () => {
    await selectedCar({ occluded: false });
    const form = screen.getByTestId("object-attributes-form");
    expect(within(form).getByText("No")).not.toBeNull();
    // `parked` has no key at all.
    expect(within(form).getByText("Not set")).not.toBeNull();
    await userEvent.click(screen.getByTestId("object-attributes-0-parked"));
    expect(within(form).queryByText("Not set")).toBeNull();
    expect(within(form).getByText("Yes")).not.toBeNull();
  });

  it("offers no clear: a boolean is answered, not emptied", async () => {
    await selectedCar({ occluded: true });
    expect(screen.queryByTestId("object-attributes-0-occluded-clear")).toBeNull();
  });
});

describe("a number", () => {
  it("commits on Enter, as a number", async () => {
    const store = await selectedCar();
    await userEvent.type(screen.getByTestId("object-attributes-0-doors"), "4{Enter}");
    expect(attributes(store)["doors"]).toBe(4);
  });

  it("commits on blur", async () => {
    const store = await selectedCar();
    await userEvent.type(screen.getByTestId("object-attributes-0-doors"), "2.5");
    expect("doors" in attributes(store)).toBe(false);
    await userEvent.tab();
    expect(attributes(store)["doors"]).toBe(2.5);
  });

  it("refuses what is not a number without writing or throwing, and shows the field invalid", async () => {
    const store = await selectedCar({ doors: 3 });
    const field = screen.getByTestId("object-attributes-0-doors") as HTMLInputElement;
    await userEvent.clear(field);
    await userEvent.type(field, "four");
    expect(field.getAttribute("aria-invalid")).toBe("true");

    await userEvent.keyboard("{Enter}");
    expect(attributes(store)["doors"]).toBe(3);
    expect(field.value).toBe("3");
    expect(store.canUndo).toBe(false);
  });

  it("reverts on Escape, and the form stays open", async () => {
    const store = await selectedCar({ doors: 3 });
    const field = screen.getByTestId("object-attributes-0-doors") as HTMLInputElement;
    await userEvent.clear(field);
    await userEvent.type(field, "9{Escape}");
    expect(field.value).toBe("3");
    expect(screen.getByTestId("object-attributes-form")).not.toBeNull();
    await userEvent.tab();
    expect(attributes(store)["doors"]).toBe(3);
    expect(store.canUndo).toBe(false);
  });

  it("clears when emptied, removing the key", async () => {
    const store = await selectedCar({ doors: 3 });
    await userEvent.clear(screen.getByTestId("object-attributes-0-doors"));
    await userEvent.keyboard("{Enter}");
    expect("doors" in attributes(store)).toBe(false);
  });

  it("clears from the × beside it", async () => {
    const store = await selectedCar({ doors: 3 });
    await userEvent.click(screen.getByTestId("object-attributes-0-doors-clear"));
    expect("doors" in attributes(store)).toBe(false);
  });
});

describe("a string", () => {
  it("is a textarea that commits on blur, once, as one undo step", async () => {
    const store = await selectedCar();
    const field = screen.getByTestId("object-attributes-0-plate");
    expect(field.tagName).toBe("TEXTAREA");
    await userEvent.type(field, "AB-12");
    // Not per keystroke: five characters are not five history entries.
    expect(store.canUndo).toBe(false);
    await userEvent.tab();
    expect(attributes(store)["plate"]).toBe("AB-12");

    store.undo();
    expect("plate" in attributes(store)).toBe(false);
    expect(store.canUndo).toBe(false);
  });

  it("commits on Enter and never adds a line", async () => {
    const store = await selectedCar();
    await userEvent.type(screen.getByTestId("object-attributes-0-plate"), "AB{Enter}");
    expect(attributes(store)["plate"]).toBe("AB");
  });

  it("reverts on Escape and writes nothing", async () => {
    const store = await selectedCar({ plate: "X" });
    const field = screen.getByTestId("object-attributes-0-plate") as HTMLTextAreaElement;
    await userEvent.type(field, "YZ{Escape}");
    expect(field.value).toBe("X");
    expect(screen.getByTestId("object-attributes-form")).not.toBeNull();
    await userEvent.tab();
    expect(attributes(store)["plate"]).toBe("X");
  });

  it("types a digit as a digit — no class hotkey reaches through the field", async () => {
    const store = await selectedCar();
    await userEvent.type(screen.getByTestId("object-attributes-0-plate"), "2{Enter}");
    expect(attributes(store)["plate"]).toBe("2");
    expect(store.document.annotations.get("a")?.label_class).toBe("car");
  });

  it("clears from the × beside it", async () => {
    const store = await selectedCar({ plate: "X" });
    await userEvent.click(screen.getByTestId("object-attributes-0-plate-clear"));
    expect("plate" in attributes(store)).toBe(false);
  });

  it("keeps a draft the selection moved on from before it could blur", async () => {
    // The canvas selects on pointer-down, which can move this form to another object
    // before the field sees a blur. A typed value is not a thing to lose silently.
    const store = await selectedCar();
    await userEvent.type(screen.getByTestId("object-attributes-0-plate"), "KEEP");
    store.select(selectOnly("t"));
    await screen.findByTestId("object-attributes-1-plate");
    expect(attributes(store)["plate"]).toBe("KEEP");
  });

  it("keeps a draft the form was closed on", async () => {
    const store = await selectedCar();
    await userEvent.type(screen.getByTestId("object-attributes-0-plate"), "KEEP");
    await userEvent.click(screen.getByTestId("object-attributes-close"));
    expect(attributes(store)["plate"]).toBe("KEEP");
  });
});

describe("required is information, never a gate", () => {
  it("marks the row and each empty required attribute, and the mark goes once answered", async () => {
    const store = await selectedCar();
    expect(screen.getByTestId("object-missing-0").getAttribute("aria-label")).toBe("Needs a value: colour, parked");
    expect(screen.getByTestId("object-attributes-0-colour-missing")).not.toBeNull();
    expect(screen.getByTestId("object-attributes-0-parked-missing")).not.toBeNull();
    // Not required, or not empty: no mark.
    expect(screen.queryByTestId("object-attributes-0-make-missing")).toBeNull();
    expect(screen.queryByTestId("object-attributes-0-occluded-missing")).toBeNull();

    await userEvent.click(screen.getByTestId("object-attributes-0-colour-red"));
    await userEvent.click(screen.getByTestId("object-attributes-0-parked"));
    expect(screen.queryByTestId("object-attributes-0-colour-missing")).toBeNull();
    expect(screen.queryByTestId("object-missing-0")).toBeNull();
    expect(attributes(store)).toMatchObject({ colour: "red", parked: true });
  });

  it("names the missing attributes in a tooltip", async () => {
    await selectedCar();
    await userEvent.hover(screen.getByTestId("object-missing-0"));
    expect((await screen.findAllByText("Needs a value: colour, parked")).length).toBeGreaterThan(0);
  });

  it("disables nothing and still lets a required value be cleared", async () => {
    const store = await selectedCar({ colour: "red" });
    await openRowMenu(userEvent, 0);
    expect(screen.getByTestId("object-delete-0").getAttribute("aria-disabled")).toBeNull();
    await userEvent.keyboard("{Escape}");
    await userEvent.click(screen.getByTestId("object-attributes-0-colour-red"));
    expect("colour" in attributes(store)).toBe(false);
    expect(screen.getByTestId("object-missing-0")).not.toBeNull();
  });
});

describe("when the document cannot be written", () => {
  it("shows the values and says why they cannot change, with every control disabled and nothing reaching the store", async () => {
    const store = await selectedCar({ colour: "red", make: "kia", doors: 3, plate: "X", occluded: true }, true);

    for (const radio of within(screen.getByRole("radiogroup", { name: "colour" })).getAllByRole("radio")) {
      expect(radio).toHaveProperty("disabled", true);
    }
    expect(screen.getByTestId("object-attributes-0-make")).toHaveProperty("disabled", true);
    expect(screen.queryByTestId("object-attributes-0-make-clear")).toBeNull();
    expect(screen.queryByTestId("object-attributes-0-colour-clear")).toBeNull();
    expect(screen.getByTestId("object-attributes-0-doors")).toHaveProperty("disabled", true);
    expect(screen.getByTestId("object-attributes-0-plate")).toHaveProperty("disabled", true);
    expect(screen.getByTestId("object-attributes-0-occluded")).toHaveProperty("disabled", true);
    expect(screen.getByTestId("object-attributes-read-only").textContent).toMatch(/read-only/i);

    await userEvent.click(screen.getByTestId("object-attributes-0-colour-blue"));
    await userEvent.click(screen.getByTestId("object-attributes-0-occluded"));
    expect(attributes(store)).toEqual({ colour: "red", make: "kia", doors: 3, plate: "X", occluded: true });
    expect(store.getSnapshot().undoLabel).toBeNull();
  });

  it("still opens, so the values can be read: the edit button is on the row", async () => {
    await selectedCar({ colour: "red" }, true);
    expect(screen.getByTestId("object-attributes-form")).not.toBeNull();
    expect(screen.getByTestId("object-attributes-0-colour-red").getAttribute("aria-checked")).toBe("true");
  });
});
