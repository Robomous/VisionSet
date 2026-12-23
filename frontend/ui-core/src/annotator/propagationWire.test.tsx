/**
 * The editor's leg of the sequence parity contract (#1768): the propagation
 * hooks, driven through the data harness against the REST exchanges the
 * application recorded for the cross-surface scenarios
 * (`tests/fixtures/wire_sequences.json`, kept current by
 * `tests/server/test_wire_fixtures.py`). Each scenario must send exactly the
 * requests the REST scenario sent, accept every answer through the generated
 * checks, and surface a refusal under the code every other surface answers.
 */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { act, renderHook, waitFor } from "@testing-library/react";
import type { JSX, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { QueryClient } from "@tanstack/react-query";

import { VisionSetDataProvider } from "../data/VisionSetDataProvider";
import { ApiError } from "../data/errors";
import { harnessClient, harnessQueryClient } from "../testing/dataHarness";
import type { SequenceRun } from "./propagationModel";
import { clearanceOf, type ClearedConnectionId } from "../data/remoteSend";
import { useAcceptSequenceProposals, useProposeSequence, useRefreshSequence, useSequenceReview, useSequenceRun } from "./propagationQueries";
import { useCancelBackgroundJob } from "./trackProposalQueries";

interface Exchange {
  readonly method: string;
  readonly path: string;
  readonly body: Record<string, unknown> | null;
  readonly status: number;
  readonly response: unknown;
}

interface Recorded {
  readonly name: string;
  readonly verb: string;
  readonly arguments: Record<string, unknown>;
  readonly refusal: string | null;
  readonly exchanges: readonly Exchange[];
}

interface Sent {
  readonly method: string;
  readonly path: string;
  readonly body: unknown;
}

const FIXTURE = JSON.parse(
  readFileSync(resolve(process.cwd(), "../../tests/fixtures/wire_sequences.json"), "utf8"),
) as { readonly scenarios: readonly Recorded[] };

const SCOPE = Symbol("propagation-wire");

/** A scenario names world entities; the recorded ids are those names in angle brackets. */
const id = (name: unknown): string => `<${String(name)}>`;

/** The REST scenario spells an unset optional field as null; the editor leaves it out, which the route reads the same. */
function omittingNullFields(body: Record<string, unknown> | null): unknown {
  return body === null ? null : Object.fromEntries(Object.entries(body).filter(([, value]) => value !== null));
}

function replay(exchanges: readonly Exchange[]): Sent[] {
  const sent: Sent[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const text = await request.text();
    sent.push({ method: request.method, path: decodeURIComponent(new URL(request.url).pathname), body: text === "" ? null : JSON.parse(text) });
    const answer = exchanges[sent.length - 1];
    if (answer === undefined) return new Response(null, { status: 599 });
    const body = answer.response === null ? null : JSON.stringify(answer.response);
    return new Response(body, { status: answer.status, headers: { "content-type": "application/json" } });
  });
  return sent;
}

type Wrapper = (props: { children: ReactNode }) => JSX.Element;

function wrapperFor(queryClient: QueryClient): Wrapper {
  return function Wrapper({ children }) {
    return (
      <VisionSetDataProvider client={harnessClient()} scope={SCOPE} makeQueryClient={() => queryClient}>
        {children}
      </VisionSetDataProvider>
    );
  };
}

/** What the editor read or was told, step by step, and the refusal it stopped on. */
class Steps {
  readonly answers: unknown[] = [];
  error: unknown = null;

  async mutation<T>(call: () => Promise<T>): Promise<T | null> {
    let out: T | null = null;
    await act(async () => {
      try {
        out = await call();
        this.answers.push(out);
      } catch (cause) {
        this.error = cause;
      }
    });
    return out;
  }

  async query<T>(read: () => { readonly isPending: boolean; readonly data: T | undefined; readonly error: unknown }): Promise<T | null> {
    await waitFor(() => expect(read().isPending).toBe(false));
    const { data, error } = read();
    if (data === undefined) {
      this.error = error;
      return null;
    }
    this.answers.push(data);
    return data;
  }
}

/** Images leave through a local connection with nothing to agree to. */
function local(connectionId: string): ClearedConnectionId {
  return clearanceOf({ id: connectionId, name: "local", connection_type: "local", endpoint_url: null })!;
}

async function readRun(steps: Steps, wrapper: Wrapper, jobId: string, runId: string): Promise<SequenceRun | null> {
  const { result } = renderHook(() => useSequenceRun(jobId, runId), { wrapper });
  return steps.query(() => result.current);
}

const DRIVERS: Record<string, (args: Record<string, unknown>, steps: Steps, wrapper: Wrapper) => Promise<void>> = {
  async sequence_propose(args, steps, wrapper) {
    const { result } = renderHook(() => useProposeSequence(id(args["job"])), { wrapper });
    const seeds = args["seeds"] as readonly (readonly [string, string])[];
    const job = await steps.mutation(() =>
      result.current.mutateAsync({
        connectionId: local(id(args["connection"])),
        sourceId: id("source"),
        start: args["start"] as number,
        end: args["end"] as number,
        direction: args["direction"] as "forward" | "backward",
        seeds: seeds.map(([occurrence, annotation]) => ({ occurrenceId: id(occurrence), annotationId: id(annotation) })),
      }),
    );
    if (job !== null) await readRun(steps, wrapper, id(args["job"]), job.id);
  },

  async sequence_run(args, steps, wrapper) {
    await readRun(steps, wrapper, id(args["job"]), id(args["run"]));
  },

  async sequence_cancel(args, steps, wrapper) {
    const { result } = renderHook(() => useCancelBackgroundJob(), { wrapper });
    if ((await steps.mutation(() => result.current.mutateAsync(id(args["run"])))) !== null) {
      await readRun(steps, wrapper, id(args["job"]), id(args["run"]));
    }
  },

  async sequence_review(args, steps, wrapper) {
    const set = (await readRun(steps, wrapper, id(args["job"]), id(args["run"])))?.proposals;
    if (set == null) return;
    const rejected = new Set((args["rejected"] as readonly number[]).map((index) => set.proposals[index]!.id));
    const { result } = renderHook(() => useSequenceReview(id(args["job"]), id(args["run"]), set.origin, set.proposals, rejected), { wrapper });
    await steps.query(() => result.current);
  },

  async sequence_accept(args, steps, wrapper) {
    expect(args["edit"], "the editor sends a proposal as it was read").toBeNull();
    const set = (await readRun(steps, wrapper, id(args["job"]), id(args["run"])))?.proposals;
    if (set == null) return;
    const { result } = renderHook(() => useAcceptSequenceProposals(id(args["job"]), id("batch")), { wrapper });
    await steps.mutation(() => result.current.mutateAsync({ origin: set.origin, proposals: set.proposals }));
  },

  async sequence_refresh(args, steps, wrapper) {
    const set = (await readRun(steps, wrapper, id(args["job"]), id(args["run"])))?.proposals;
    if (set == null) return;
    const seeds = args["seeds"] as readonly (readonly [string, string])[];
    const { result } = renderHook(() => useRefreshSequence(id(args["job"])), { wrapper });
    const job = await steps.mutation(() =>
      result.current.mutateAsync({
        connectionId: local(set.origin.connection_id),
        origin: set.origin,
        proposals: set.proposals,
        seeds: seeds.map(([occurrence, annotation]) => ({ occurrenceId: id(occurrence), annotationId: id(annotation) })),
      }),
    );
    if (job !== null) await readRun(steps, wrapper, id(args["job"]), job.id);
  },
};

describe("the editor's sequence hooks against the recorded REST exchanges", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("replays at least one scenario per verb it drives", () => {
    expect(new Set(FIXTURE.scenarios.map((one) => one.verb))).toEqual(new Set(Object.keys(DRIVERS)));
  });

  it.each(FIXTURE.scenarios.map((one) => [one.name, one] as const))("%s", async (_name, scenario) => {
    const drive = DRIVERS[scenario.verb];
    if (drive === undefined) throw new Error(`no editor driver for ${scenario.verb}`);
    const sent = replay(scenario.exchanges);
    const steps = new Steps();

    await drive(scenario.arguments, steps, wrapperFor(harnessQueryClient()));

    expect(sent).toEqual(scenario.exchanges.map(({ method, path, body }) => ({ method, path, body: omittingNullFields(body) })));
    expect(steps.answers).toEqual(scenario.exchanges.filter((one) => one.status < 400).map((one) => one.response));
    if (scenario.refusal === null) {
      expect(steps.error).toBeNull();
    } else {
      const last = scenario.exchanges.at(-1)!;
      expect(steps.error).toBeInstanceOf(ApiError);
      expect(steps.error).toMatchObject({ code: scenario.refusal, status: last.status });
    }
  });
});
