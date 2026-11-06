import type { StepEvent } from "../api/types";
import { own } from "./benchmarks";

const STEP_LABELS: Record<string, string> = {
  plan: "Planning",
  research: "Searching sources",
  gaps: "Checking for gaps",
  write: "Writing claims",
  verify: "Reviewer checking claims",
  finalize: "Done",
};

/** The agent steps in the order they run. */
export const STEP_ORDER = ["plan", "research", "gaps", "write", "verify", "finalize"] as const;

/** The plain-word name of an agent step. An unknown step shows its own name. */
export function stepLabel(step: string): string {
  return own(STEP_LABELS, step) ?? step;
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

export function formatSeconds(s: number): string {
  if (!Number.isFinite(s) || s < 0) return "0.0 s";
  if (s < 59.95) return `${s.toFixed(1)} s`;
  // Round the total first, so that 119.6 s gives "2 min 0 s", not "1 min 60 s".
  const total = Math.round(s);
  return `${Math.floor(total / 60)} min ${total % 60} s`;
}

interface TimelineProps {
  steps: StepEvent[];
  /** True while the agent runs. Then the last step is the current step. */
  running: boolean;
}

/**
 * The live list of agent steps: one row for each step event, in the order of arrival.
 * The current step has the pink mark. A screen reader reads each new row.
 */
export default function Timeline({ steps, running }: TimelineProps) {
  return (
    <ol className="timeline" aria-live="polite" aria-label="Agent steps">
      {steps.map((s, i) => {
        const current = running && i === steps.length - 1;
        const cls = current ? "timeline__step timeline__step--current" : "timeline__step timeline__step--done";
        return (
          <li key={i} className={cls} aria-current={current ? "step" : undefined}>
            <span className={current ? "timeline__name mark mark--sweep" : "timeline__name"}>{stepLabel(s.step)}</span>
            <span className="timeline__meta">
              {plural(s.claims, "claim", "claims")}, {plural(s.passages, "passage", "passages")},{" "}
              {formatSeconds(s.elapsed_s)}
            </span>
          </li>
        );
      })}
      {running && steps.length === 0 && (
        <li className="timeline__step timeline__step--waiting">
          <span className="timeline__name">Starting</span>
          <span className="timeline__meta">The agent gets ready.</span>
        </li>
      )}
    </ol>
  );
}
