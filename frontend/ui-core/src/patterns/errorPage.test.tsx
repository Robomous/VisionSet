/**
 * The pages that cannot be what was asked for, and their one way on.
 *
 * What a browser answers — the block on the screen's centre, the box looking
 * around and following the pointer — is held by `frontend/app/e2e/error-pages.spec.ts`.
 * This holds the contract a host relies on: one action at most, a link that
 * routes a plain click and leaves every other click to the browser, no dead
 * button, and a missing project or job taking the whole page instead of
 * alerts over an empty frame.
 */

import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "@robomous/ui-core";

import { AnnotationPage } from "../annotator/AnnotationPage";
import { ProjectScreen } from "../screens/ProjectScreen";
import { renderWithData } from "../testing/dataHarness";
import { stubResizeObserver } from "../testing/resizeObserver.js";
import { ErrorLink, ErrorPage } from "./ErrorPage";
import { isNotOnRecord, recordNoun } from "./error/recordNoun";

const PROJECT = "11111111-1111-4111-8111-111111111111";
const JOB = "22222222-2222-4222-8222-222222222222";

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("ErrorPage", () => {
  it("is a headline, a line and one way on, with the drawing hidden from assistive technology", () => {
    render(<ErrorPage kind="route" subject="overvew" title="No such page" description="Nothing lives here." action={<button type="button">Back to projects</button>} />);
    expect(screen.getByRole("heading", { name: "No such page" })).toBeTruthy();
    expect(screen.getByText("Nothing lives here.")).toBeTruthy();
    expect(screen.getAllByRole("button")).toHaveLength(1);
    const art = document.querySelector("[data-art=viewfinder]");
    expect(art?.getAttribute("aria-hidden")).toBe("true");
    // The box asks for what was asked for.
    expect(art?.querySelector("[data-tag]")?.textContent).toBe("overvew?");
  });

  it("draws no button where the host has nowhere to send anybody", () => {
    render(<ErrorPage kind="record" subject="project" title="No such project" />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    expect(document.querySelector("[data-tag]")?.textContent).toBe("project · gone");
  });

  it("tags a failed screen's box as the error it is", () => {
    render(<ErrorPage kind="crash" title="Something in this screen stopped working" />);
    expect(document.querySelector("[data-error-page]")?.getAttribute("data-error-page")).toBe("crash");
    expect(document.querySelector("[data-tag]")?.textContent).toBe("error");
  });
});

describe("ErrorLink", () => {
  it("is a real link, routed by the host on a plain click", () => {
    const onNavigate = vi.fn();
    render(<ErrorLink to={{ href: "/projects", onNavigate }}>Back to projects</ErrorLink>);
    const link = screen.getByRole("link", { name: "Back to projects" });
    expect(link.getAttribute("href")).toBe("/projects");
    fireEvent.click(link);
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });

  it("leaves a modified click to the browser, so it can open a new tab", () => {
    const onNavigate = vi.fn();
    render(<ErrorLink to={{ href: "/projects", onNavigate }}>Back to projects</ErrorLink>);
    // Stands in for the browser's own new tab, after the link has had its say.
    const browser = (event: Event): void => event.preventDefault();
    window.addEventListener("click", browser);
    fireEvent.click(screen.getByRole("link"), { metaKey: true });
    window.removeEventListener("click", browser);
    expect(onNavigate).not.toHaveBeenCalled();
  });
});

describe("recordNoun", () => {
  it("reads the record's noun off its refusal code", () => {
    expect(recordNoun("PROJECT_NOT_FOUND")).toBe("project");
    expect(recordNoun("INGEST_JOB_NOT_FOUND")).toBe("ingest job");
    expect(recordNoun("SOMETHING_ELSE")).toBe("page");
    expect(recordNoun(undefined)).toBe("page");
  });

  it("knows a record is gone by its code, not its status", () => {
    expect(isNotOnRecord("JOB_NOT_FOUND")).toBe(true);
    expect(isNotOnRecord("SCHEMA_DRAFT_NOT_FOUND")).toBe(true);
    expect(isNotOnRecord("JOB_LOCKED")).toBe(false);
    expect(isNotOnRecord(undefined)).toBe(false);
  });
});

describe("a record that is not there", () => {
  beforeEach(() => {
    stubResizeObserver();
    vi.stubGlobal("matchMedia", (query: string) => ({ media: query, matches: true, addEventListener: () => {}, removeEventListener: () => {} }));
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("takes a missing project's whole page — no tabs over an empty frame, no section refusing beneath", async () => {
    vi.stubGlobal("fetch", async (request: Request) => {
      const path = new URL(request.url).pathname;
      if (path.startsWith(`/projects/${PROJECT}`)) return json({ code: "PROJECT_NOT_FOUND", message: `project ${PROJECT} not found` }, 404);
      return json({ items: [], total: 0 });
    });
    const onNavigate = vi.fn();
    renderWithData(<ProjectScreen projectId={PROJECT} toProjects={{ href: "/projects", onNavigate }} />);

    const page = await screen.findByTestId("project-not-found");
    expect(page.textContent).toContain("No such project");
    expect(page.textContent).toContain("That project is no longer on record.");
    expect(page.textContent).not.toContain(PROJECT);
    expect(screen.queryByTestId("project-screen")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    // One way on, and it is the project list.
    expect(screen.getAllByRole("link")).toHaveLength(1);
    fireEvent.click(screen.getByRole("link", { name: "Back to projects" }));
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });

  it("fills the annotator's window for a job that is not on record, without a Try again", async () => {
    vi.stubGlobal("fetch", async (request: Request) => {
      const path = new URL(request.url).pathname;
      if (path === `/jobs/${JOB}`) return json({ code: "JOB_NOT_FOUND", message: `job ${JOB} not found` }, 404);
      return json({ items: [], total: 0 });
    });
    renderWithData(
      <TooltipProvider>
        <AnnotationPage jobId={JOB} toProjects={{ href: "/projects", onNavigate: () => {} }} />
      </TooltipProvider>,
    );

    const page = await screen.findByTestId("job-not-found");
    expect(page.textContent).toContain("No such job");
    expect(page.textContent).toContain("That job is no longer on record.");
    expect(screen.queryByRole("button", { name: /try again/i })).toBeNull();
    expect(screen.getByRole("link", { name: "Back to projects" }).getAttribute("href")).toBe("/projects");
  });
});
