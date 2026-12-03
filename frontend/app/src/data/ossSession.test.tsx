/**
 * The OSS session, driven end to end without a server.
 *
 * The subject is the 401 flow, and it is the one behaviour here that cannot be
 * checked any other way: it spans the provider, the query cache, the session
 * storage and the gate, and each of those in isolation looks fine. `createOssDataClient`
 * takes a `fetch` for exactly this — `openapi-fetch` offers the option, so no seam
 * was invented, and production never passes one.
 *
 * `sessionStorage` is real here (jsdom provides it) and cleared between tests, so
 * what is asserted is the storage the product actually uses rather than a double
 * of it.
 *
 * ## Why the base URL is absolute here and empty in production
 *
 * Production passes `""` — same origin — because `visionset server` serves the bundle
 * at `/app` and the API at the root, so a relative request already lands on it. That
 * cannot be exercised under vitest: jsdom does **not** replace Node's `Request`, and
 * undici's requires an absolute URL, so `new Request("/projects")` throws *"Failed
 * to parse URL"* before any stub is consulted. It is an artifact of the runner, not
 * a property of the client, and the fix is one absolute host rather than a fetch
 * double that hides it.
 */

import { QueryClient, useQuery } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { JSX } from "react";

import { useApiClient, useBrowserInferenceRuntime, Async, unwrap, checks, type SettingsAccess } from "@visionset/ui-core";
import { readToken, writeToken } from "./token";
import { OssSessionProvider, useOssSession } from "./OssSession";

/** One listed project, digest and all — the shape `GET /projects` answers with. */
const HIGHWAY = {
  id: "p1",
  name: "highway",
  description: null,
  thumbnail_asset_id: null,
  thumbnail_hash: null,
  created_at: null,
  digest: {
    asset_count: 0,
    annotated_asset_count: 0,
    annotated_fraction: 0,
    class_count: 0,
    batch_count: 0,
    frames_left: 0,
    frames_in_review: 0,
    dataset_asset_count: 0,
    latest_release: null,
    last_activity_at: null,
    stage: "empty",
  },
};
import { TokenGate } from "../shell/TokenGate";
import { useSettingsAccess } from "../shell/useSettingsAccess";

afterEach(() => {
  globalThis.sessionStorage.clear();
});

/**
 * A `fetch` that answers from a table, and records what it was asked.
 *
 * `GET /session` is answered *outside* the table and consumes nothing from it.
 * The provider asks for a browser session before anything else whenever there is
 * no token, and letting that request eat the first row would silently shift
 * every answer in every test by one — a failure that reads as the client sending
 * the wrong request. `session` is what the server says, and `false` is the default
 * because "this browser was not served by the API" is what a test about *tokens*
 * is describing.
 */
function stubFetch(
  answers: readonly [number, unknown][],
  { session = false }: { session?: boolean } = {},
): {
  fetch: (input: Request | string) => Promise<Response>;
  calls: Request[];
} {
  const calls: Request[] = [];
  let index = 0;
  const json = (status: number, body: unknown): Promise<Response> =>
    Promise.resolve(
      new Response(JSON.stringify(body), {
        status,
        headers: { "content-type": "application/json" },
      }),
    );
  return {
    calls,
    fetch: (input) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.endsWith("/session")) return json(200, { issued: session });
      calls.push(input as Request);
      const [status, body] = answers[Math.min(index++, answers.length - 1)];
      return json(status, body);
    },
  };
}

/** Any absolute origin. See the note above about undici's `Request`. */
const API = "http://visionset.test";

/** Retries off: a test asserting a failure should not wait for three of them. */
function silentClient(): QueryClient {
  return new QueryClient({ defaultOptions: { queries: { retry: false } } });
}

function Projects(): JSX.Element {
  const client = useApiClient();
  const query = useQuery({
    queryKey: ["projects"],
    queryFn: async () => unwrap(await client.GET("/projects", {}), checks.checkListProjects),
  });
  return (
    <Async query={query} empty={{ title: "No projects yet" }}>
      {(page) => <ul data-testid="projects">{page.items.map((p) => <li key={p.id}>{p.name}</li>)}</ul>}
    </Async>
  );
}

describe("the client carries the credential", () => {
  it("sends the token as a bearer header, and nothing when there is none", async () => {
    writeToken("secret-token");
    const stub = stubFetch([[200, { items: [HIGHWAY], total: 1 }]]);
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <Projects />
      </OssSessionProvider>,
    );

    await waitFor(() => expect(stub.calls.length).toBeGreaterThan(0));
    // The provider's own client, not one the test built: `createOssDataClient` bakes
    // the header in at construction, so this is the claim that the session and the
    // client cannot drift.
    expect(stub.calls[0].headers.get("authorization")).toBe("Bearer secret-token");
    expect(stub.calls[0].url).toBe(`${API}/projects`);

    vi.unstubAllGlobals();
  });
});

describe("the browser inference runtime", () => {
  it("provides a browser inference runtime to descendants", async () => {
    const stub = stubFetch([[200, { items: [], total: 0 }]]);
    vi.stubGlobal("fetch", stub.fetch);

    let seen: unknown;
    function Probe(): null {
      seen = useBrowserInferenceRuntime();
      return null;
    }

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <Probe />
      </OssSessionProvider>,
    );

    await waitFor(() => expect(seen).not.toBeNull());

    vi.unstubAllGlobals();
  });
});

describe("the browser session", () => {
  it("signs in with no token at all when the server issues one", async () => {
    const stub = stubFetch([[200, { items: [HIGHWAY], total: 1 }]], {
      session: true,
    });
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    // The browser session at the level this package owns it: the product, with
    // nothing typed.
    await waitFor(() => expect(screen.queryByTestId("projects")).not.toBeNull());
    expect(screen.queryByTestId("token-input")).toBeNull();
    // Nothing was stored, because there is nothing to store: the credential is an
    // `HttpOnly` cookie no script here can read.
    expect(readToken()).toBeNull();
    // And the request carried no bearer header — the browser attached the cookie.
    expect(stub.calls[0].headers.get("authorization")).toBeNull();

    vi.unstubAllGlobals();
  });

  it("shows the form when the server will not sign this browser in", async () => {
    const stub = stubFetch([[200, { items: [], total: 0 }]]);
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    await waitFor(() => expect(screen.queryByTestId("token-input")).not.toBeNull());
    // The gate rendered *nothing* while it asked, never the form: a login screen
    // that flashes in front of somebody who never has to see one is worse than a
    // frame of blank.
    expect(stub.calls.length).toBe(0);

    vi.unstubAllGlobals();
  });

  it("does not sign a session back in the instant it is refused", async () => {
    // The loop this guards against: a 401 signs out, signing out would re-ask,
    // the server would say yes, and the gate would never settle.
    const stub = stubFetch([[401, { code: "UNAUTHORIZED", message: "Not authenticated." }]], {
      session: true,
    });
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    await waitFor(() => expect(screen.queryByTestId("token-input")).not.toBeNull());
    // Still the form a beat later, rather than the gate oscillating.
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(screen.queryByTestId("token-input")).not.toBeNull();

    vi.unstubAllGlobals();
  });

  it("signing out of a browser session makes the previous cache unreachable", async () => {
    // The token is `null` for the whole of this test: a browser session never has
    // one. If the client were keyed on the token, nothing would change here and the
    // signed-out application would read the signed-in application's answers.
    const signedIn = stubFetch(
      [[200, { items: [HIGHWAY], total: 1 }]],
      { session: true },
    );
    vi.stubGlobal("fetch", signedIn.fetch);

    function SignOutButton(): JSX.Element {
      const { signOut } = useOssSession();
      return (
        <button type="button" data-testid="sign-out" onClick={signOut}>
          Sign out
        </button>
      );
    }

    // `Projects` sits OUTSIDE `TokenGate` here, deliberately. `signOut` sets
    // `access` to `"none"`, and the gate then renders `TokenForm` INSTEAD of its
    // children — so a reading component placed *inside* the gate is unmounted by
    // the gate itself the instant sign-out happens, and "highway" would vanish
    // whether or not the cache were isolated. Keeping `Projects` mounted across
    // the transition is what makes the assertion below about the cache rather
    // than about the gate.
    const view = render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <Projects />
        <TokenGate>
          <SignOutButton />
        </TokenGate>
      </OssSessionProvider>,
    );

    await waitFor(() => expect(screen.getByTestId("projects").textContent).toContain("highway"));

    // A server answering a different list once signed out.
    const signedOut = stubFetch([[200, { items: [], total: 0 }]]);
    vi.stubGlobal("fetch", signedOut.fetch);

    await userEvent.click(screen.getByTestId("sign-out"));
    // Synchronous, deliberately not behind `waitFor`: the claim is that "highway"
    // never paints again, not merely that it is gone once things settle — and
    // `Projects` is still mounted right here to make that claim mean something.
    expect(view.container.textContent).not.toContain("highway");

    // And the isolation was not merely a paint that happened to go blank: a fresh
    // request actually went out under the new identity, proving the remount
    // re-fetched rather than the old answer merely being unmounted somewhere.
    await waitFor(() => expect(signedOut.calls.length).toBeGreaterThan(0));

    // The gate goes back to the form, because signing out of a browser session
    // leaves no credential at all.
    await waitFor(() => expect(screen.queryByTestId("token-input")).not.toBeNull());

    vi.unstubAllGlobals();
  });
});

describe("the 401 flow", () => {
  it("signs out and returns to the token form when a request is refused", async () => {
    writeToken("revoked-token");
    const stub = stubFetch([[401, { code: "UNAUTHORIZED", message: "Not authenticated." }]]);
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    // Started inside the gate, because a token was in storage…
    expect(screen.queryByTestId("token-input")).toBeNull();

    // …and the refusal puts us back at the form, with the credential forgotten.
    await waitFor(() => expect(screen.queryByTestId("token-input")).not.toBeNull());
    expect(readToken()).toBeNull();

    vi.unstubAllGlobals();
  });

  it("does not sign out for a failure that is not about the credential", async () => {
    writeToken("good-token");
    const stub = stubFetch([[503, { code: "WORKSPACE_BUSY", message: "Another writer holds it." }]]);
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    // The error surface, not the sign-in form — and the code is what it leads with.
    await waitFor(() => expect(screen.queryByText("WORKSPACE_BUSY")).not.toBeNull());
    expect(screen.queryByTestId("token-input")).toBeNull();
    expect(readToken()).toBe("good-token");

    vi.unstubAllGlobals();
  });
});

describe("the token form", () => {
  // `findByTestId`, not `getByTestId`: the gate renders nothing until the browser
  // session probe answers, so the form arrives one microtask after the render —
  // which is the behaviour that keeps a login screen from flashing in front of
  // somebody who never has to see one.
  it("verifies a token before adopting it, and keeps a refused one out of storage", async () => {
    const stub = stubFetch([[401, { code: "UNAUTHORIZED", message: "Not authenticated." }]]);
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    await screen.findByTestId("token-input");
    expect(
      screen.getByRole("heading", { level: 2, name: /connect to a workspace/i }),
    ).not.toBeNull();

    await userEvent.type(screen.getByTestId("token-input"), "wrong");
    await userEvent.click(screen.getByTestId("token-submit"));

    await waitFor(() => expect(screen.queryByTestId("token-error")).not.toBeNull());
    // The refusal reads as a refusal — not "no projects", which is what letting the
    // first screen fail would have shown.
    expect(screen.getByTestId("token-error").textContent).toContain("refused");
    expect(readToken()).toBeNull();

    vi.unstubAllGlobals();
  });

  it("says the server is not answering rather than blaming the token", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new TypeError("Failed to fetch")));

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    await userEvent.type(await screen.findByTestId("token-input"), "anything");
    await userEvent.click(screen.getByTestId("token-submit"));

    await waitFor(() => expect(screen.queryByTestId("token-error")).not.toBeNull());
    expect(screen.getByTestId("token-error").textContent).toContain("visionset server");

    vi.unstubAllGlobals();
  });

  it("adopts a token the server accepts and shows the app", async () => {
    const stub = stubFetch([
      [200, { items: [], total: 0 }],
      [200, { items: [HIGHWAY], total: 1 }],
    ]);
    vi.stubGlobal("fetch", stub.fetch);

    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Projects />
        </TokenGate>
      </OssSessionProvider>,
    );

    await userEvent.type(await screen.findByTestId("token-input"), "good-token");
    await userEvent.click(screen.getByTestId("token-submit"));

    await waitFor(() => expect(screen.queryByTestId("projects")).not.toBeNull());
    expect(readToken()).toBe("good-token");

    vi.unstubAllGlobals();
  });
});

describe("what Settings → Access is given", () => {
  /** The access the session offers, as the probe last saw it, and the session it came from. */
  function mount(stub: ReturnType<typeof stubFetch>): { seen: () => SettingsAccess | undefined; held: () => string | null } {
    vi.stubGlobal("fetch", stub.fetch);
    let access: SettingsAccess | undefined;
    let token: string | null = null;
    function Probe(): null {
      access = useSettingsAccess();
      token = useOssSession().token;
      return null;
    }
    render(
      <OssSessionProvider baseUrl={API} makeQueryClient={silentClient}>
        <TokenGate>
          <Probe />
        </TokenGate>
      </OssSessionProvider>,
    );
    return { seen: () => access, held: () => token };
  }

  /** Ask the offered access to adopt a token, as Settings does, and answer what it said. */
  async function adopt(view: ReturnType<typeof mount>, candidate: string): Promise<string | null> {
    const access = view.seen();
    if (access === undefined) throw new Error("no access is offered yet");
    let said: string | null = "unset";
    await act(async () => {
      said = await access.adoptToken(candidate);
    });
    return said;
  }

  it("on a browser session names it and offers no sign out", async () => {
    const view = mount(stubFetch([[200, { items: [], total: 0 }]], { session: true }));
    await waitFor(() => expect(view.seen()?.credential).toBe("session"));
    expect(view.seen()?.onSignOut).toBeUndefined();
    vi.unstubAllGlobals();
  });

  it("on a token names it, and signing out forgets it", async () => {
    writeToken("secret-token");
    const view = mount(stubFetch([[200, { items: [], total: 0 }]]));
    await waitFor(() => expect(view.seen()?.credential).toBe("token"));
    act(() => view.seen()?.onSignOut?.());
    expect(readToken()).toBeNull();
    // Back at the gate: the first-entry form, which is the only place left to type one.
    await waitFor(() => expect(screen.queryByTestId("token-input")).not.toBeNull());
    vi.unstubAllGlobals();
  });

  it("adopts a different token only once the server accepts it", async () => {
    const stub = stubFetch([[200, { items: [], total: 0 }]], { session: true });
    const view = mount(stub);
    await waitFor(() => expect(view.seen()?.credential).toBe("session"));
    expect(await adopt(view, "new-token")).toBeNull();
    // The probe carried the candidate as a bearer, and only then was it adopted.
    expect(stub.calls.at(-1)?.headers.get("authorization")).toBe("Bearer new-token");
    expect(readToken()).toBe("new-token");
    expect(view.held()).toBe("new-token");
    await waitFor(() => expect(view.seen()?.credential).toBe("token"));
    vi.unstubAllGlobals();
  });

  it("refuses a rejected token in one sentence, and adopts nothing", async () => {
    const view = mount(stubFetch([[401, { code: "UNAUTHORIZED", message: "Invalid or missing bearer token", detail: null }]], { session: true }));
    await waitFor(() => expect(view.seen()?.credential).toBe("session"));
    expect(await adopt(view, "bad")).toMatch(/^That token was refused/);
    expect(readToken()).toBeNull();
    expect(view.seen()?.credential).toBe("session");
    vi.unstubAllGlobals();
  });

  it("tells a server that is not answering apart from a refused token", async () => {
    const stub = stubFetch([[200, { items: [], total: 0 }]], { session: true });
    const view = mount(stub);
    await waitFor(() => expect(view.seen()?.credential).toBe("session"));
    vi.stubGlobal("fetch", (input: Request | string) => {
      const url = typeof input === "string" ? input : input.url;
      if (url.endsWith("/projects")) return Promise.reject(new TypeError("Failed to fetch"));
      return stub.fetch(input);
    });
    expect(await adopt(view, "anything")).toMatch(/Is `visionset server` running\?/);
    expect(readToken()).toBeNull();
    vi.unstubAllGlobals();
  });
});
