import { afterEach, describe, expect, it, vi } from "vitest";

import {
  KEEP_DRAWING_TOOL_PREF,
  clearPrefs,
  readFlagPref,
  readPref,
  resetDismissedTips,
  resetPanelWidths,
  writeFlagPref,
  writePref,
} from "./prefs";

const KEPT = {
  theme: "dark",
  "suggest.connection.p1": "c1",
  "suggest.target.p1": "server",
  "density.images": "3",
};

function seed(entries: Record<string, string>): void {
  for (const [key, value] of Object.entries(entries)) writePref(key, value);
}

function expectKept(): void {
  for (const [key, value] of Object.entries(KEPT)) expect(readPref(key)).toBe(value);
  expect(localStorage.getItem("visionset.rail")).toBe("expanded");
  expect(localStorage.getItem("visionset.open-projects")).toBe("[]");
}

afterEach(() => {
  vi.restoreAllMocks();
  clearPrefs();
  localStorage.clear();
});

describe("resetPanelWidths", () => {
  it("clears every panel width and nothing else, answering how many there were", () => {
    seed({ ...KEPT, "detail-width:model-sheet": "600", "detail-width:batch-sheet": "500", "autolabel.dismissed.p1": "2" });
    localStorage.setItem("visionset.rail", "expanded");
    localStorage.setItem("visionset.open-projects", "[]");
    expect(resetPanelWidths()).toBe(2);
    expect(readPref("detail-width:model-sheet")).toBeNull();
    expect(readPref("detail-width:batch-sheet")).toBeNull();
    expect(readPref("autolabel.dismissed.p1")).toBe("2");
    expectKept();
  });

  it("answers zero when nothing was stored", () => {
    expect(resetPanelWidths()).toBe(0);
  });
});

describe("resetDismissedTips", () => {
  it("clears every offer dismissal and the seen-once hint and nothing else", () => {
    seed({
      ...KEPT,
      "autolabel.dismissed.p1": "2",
      "autolabel.dismissed.p2": "0",
      "annotator.precise-device": "seen",
      "detail-width:model-sheet": "600",
    });
    localStorage.setItem("visionset.rail", "expanded");
    localStorage.setItem("visionset.open-projects", "[]");
    expect(resetDismissedTips()).toBe(3);
    expect(readPref("autolabel.dismissed.p1")).toBeNull();
    expect(readPref("autolabel.dismissed.p2")).toBeNull();
    expect(readPref("annotator.precise-device")).toBeNull();
    expect(readPref("detail-width:model-sheet")).toBe("600");
    expectKept();
  });
});

describe("a reset when the browser refuses storage", () => {
  it("clears the in-memory copy, so the default returns before a reload", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("refused", "SecurityError");
    });
    writePref("detail-width:model-sheet", "600");
    expect(readPref("detail-width:model-sheet")).toBe("600");
    expect(resetPanelWidths()).toBe(1);
    expect(readPref("detail-width:model-sheet")).toBeNull();
  });
});

describe("a flag preference", () => {
  it("is off when nothing was stored", () => {
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(false);
  });

  it("round-trips on and off", () => {
    writeFlagPref(KEEP_DRAWING_TOOL_PREF, true);
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(true);
    expect(localStorage.getItem(`visionset.prefs.${KEEP_DRAWING_TOOL_PREF}`)).toBe("true");
    writeFlagPref(KEEP_DRAWING_TOOL_PREF, false);
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(false);
  });

  it.each(["1", "yes", "TRUE", " true", "on", ""])("reads %j as off", (stored) => {
    localStorage.setItem(`visionset.prefs.${KEEP_DRAWING_TOOL_PREF}`, stored);
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(false);
  });

  it("holds for the session when the browser refuses storage", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("refused", "SecurityError");
    });
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(false);
    writeFlagPref(KEEP_DRAWING_TOOL_PREF, true);
    expect(readFlagPref(KEEP_DRAWING_TOOL_PREF)).toBe(true);
  });
});
