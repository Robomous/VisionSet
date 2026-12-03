/**
 * Create's writes as an activity card: a head with the write under way, which
 * step of how many it is and the time so far; then *Activity*, folding, one row
 * per write — a filled check and its time once done, a spinner while it runs,
 * a dashed circle until it starts — each with a line of what it holds.
 *
 * Times are read off a clock this card keeps while the writes run (every
 * 100 ms, only then): a write starts when the one before it ends, so each
 * row's time is the gap between two marks. Nothing here decides anything; it
 * draws `useNewProject`'s phase.
 */

import { Check, ChevronDown, CircleAlert, CircleDashed } from "lucide-react";
import { useEffect, useState, type JSX } from "react";

import { Spinner, cn } from "@robomous/ui-core";
import { formatBytes, formatCount } from "../../lib/format";
import { Failures } from "../addImages/ingestRun";
import { EASE } from "../addImages/motion";
import { phaseLabel, phaseState, spentWords, type Phase } from "./newProjectRules";
import type { NewProject } from "./useNewProject";

interface Mark {
  readonly phase: Phase | "end";
  readonly at: number;
}

/** A clock that ticks while `running`, and the marks each new phase (and the end) leaves on it. */
function useMarks(phase: Phase | null, settled: boolean): { readonly marks: readonly Mark[]; readonly now: number } {
  const [now, setNow] = useState(() => performance.now());
  const [marks, setMarks] = useState<readonly Mark[]>([]);
  const running = phase !== null && !settled;
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setNow(performance.now()), 100);
    return () => window.clearInterval(timer);
  }, [running]);
  // A new phase, or the end, is marked at the clock's latest reading — adjusted while rendering, not in an effect.
  const last = marks.at(-1)?.phase ?? null;
  const want: Phase | "end" | null = settled ? "end" : phase;
  if (want !== null && want !== last && !(last === "end")) setMarks([...marks, { phase: want, at: now }]);
  return { marks, now };
}

/** What a write holds, in a line under it. */
function detailOf(phase: Phase, project: NewProject): string | null {
  const { flow } = project;
  switch (phase) {
    case "project":
      return project.form.description.trim() === "" ? null : project.form.description.trim();
    case "schema":
      return project.kept.map((one) => one.name).join(", ");
    case "upload":
      return `${formatCount(flow.files.length)} ${flow.kind === "scans" ? "scans" : "files"} · ${formatBytes(flow.files.reduce((sum, file) => sum + file.size, 0))}`;
    case "fill": {
      if (flow.kind === "video") {
        const progress = flow.clip.progress;
        return progress === null ? `${formatCount(flow.clip.expected)} frames` : `${formatCount(progress.materialized)} of ${formatCount(progress.expected)} frames`;
      }
      const job = flow.run.job;
      if (job === null) return null;
      return job.total == null ? `${formatCount(job.processed)} added` : `${formatCount(job.processed)} of ${formatCount(job.total)} added`;
    }
  }
}

export function CreationRun({ project }: { readonly project: NewProject }): JSX.Element {
  const { phase, phases, failure, done } = project;
  const settled = done || failure !== null;
  const { marks, now } = useMarks(phase, settled);
  const [open, setOpen] = useState(true);
  const facts = { name: project.form.name, classes: project.kept.length, files: project.flow.files.length, kind: project.flow.kind, batch: project.batchName };
  const start = marks[0]?.at ?? now;
  const end = marks.find((one) => one.phase === "end")?.at ?? now;
  const at = phase === null ? 0 : phases.indexOf(phase);
  const spent = (one: Phase): string | null => {
    const from = marks.findIndex((mark) => mark.phase === one);
    const to = marks[from + 1];
    return from < 0 || to === undefined ? null : spentWords(to.at - (marks[from]?.at ?? 0));
  };

  return (
    <section className="overflow-hidden rounded-xl border border-border" aria-label="Creating the project" data-testid="new-project-run">
      <header className="flex items-center gap-3 px-4 py-3">
        <RunIcon state={done ? "done" : failure !== null ? "failed" : "running"} />
        <span className="min-w-0 flex-1 truncate text-sm font-medium">{done ? `Created ${project.form.name.trim()}` : phase === null ? "" : phaseLabel(phase, facts)}</span>
        <span className="shrink-0 text-xs text-muted-foreground tabular-nums" aria-live="off">
          {done ? `${phases.length} steps` : `Step ${at + 1} of ${phases.length}`}
          <span className="ml-3">{spentWords(end - start)}</span>
        </span>
      </header>
      <div className="border-t border-border/70">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((was) => !was)}
          className="flex items-center gap-1 px-4 pt-2.5 pb-1 text-xs text-muted-foreground outline-none hover:text-foreground focus-visible:text-foreground"
        >
          Activity
          <ChevronDown className={cn("size-3.5 transition-transform duration-200 motion-reduce:transition-none", !open && "-rotate-90")} style={{ transitionTimingFunction: EASE }} aria-hidden="true" />
        </button>
        {open && (
          <ol className="flex flex-col gap-0.5 px-4 pt-1 pb-3" aria-live="polite">
            {phases.map((one) => {
              const state = phaseState(one, done ? null : phase, phases, failure !== null);
              const shown = done ? "done" : state;
              const detail = shown === "waiting" ? null : detailOf(one, project);
              const time = shown === "done" ? spent(one) : null;
              return (
                <li key={one} className="flex gap-2.5 py-1" data-state={shown} data-testid={`new-project-run-${one}`}>
                  <span className="grid h-5 shrink-0 place-items-center">
                    <RunIcon state={shown} />
                  </span>
                  <div className="flex min-w-0 flex-1 flex-col">
                    <span className={cn("text-sm", shown === "waiting" ? "text-muted-foreground" : "text-foreground")}>{phaseLabel(one, facts)}</span>
                    {detail !== null && detail !== "" && <span className="truncate text-xs text-muted-foreground tabular-nums">{detail}</span>}
                    {shown === "failed" && (
                      <p className="pt-0.5 text-xs text-pretty text-destructive" data-testid="create-error">
                        {failure}
                      </p>
                    )}
                    {shown === "failed" && one === "fill" && project.flow.run.job !== null && <Failures failures={project.flow.run.job.failures} />}
                  </div>
                  {time !== null && <span className="shrink-0 pt-0.5 text-xs text-muted-foreground tabular-nums">{time}</span>}
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </section>
  );
}

/** Done fills its circle (and scales in once), running spins, failed alerts, waiting is a dashed outline. */
function RunIcon({ state }: { readonly state: "done" | "running" | "failed" | "waiting" }): JSX.Element {
  if (state === "done") {
    return (
      <span
        className="grid size-4 place-items-center rounded-full bg-success text-background transition-[scale,opacity] duration-200 starting:scale-50 starting:opacity-0 motion-reduce:transition-none"
        style={{ transitionTimingFunction: EASE }}
      >
        <Check className="size-2.5" strokeWidth={3} aria-label="Done" />
      </span>
    );
  }
  if (state === "running") return <Spinner className="size-4 text-muted-foreground" aria-label="Running" />;
  if (state === "failed") return <CircleAlert className="size-4 text-destructive" aria-label="Stopped" />;
  return <CircleDashed className="size-4 text-muted-foreground/60" aria-label="Not started" />;
}
