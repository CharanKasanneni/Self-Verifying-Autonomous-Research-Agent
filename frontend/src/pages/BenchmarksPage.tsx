import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listRuns, UNEXPECTED_RESPONSE } from "../api/client";
import type { RunSummary } from "../api/types";
import { SplitBadge } from "../components/StatusBadge";
import { shortDate } from "../components/benchmarks";
import "./BenchmarksPage.css";

export const RUN_COMMANDS = [
  "python -m backend.eval.cli run --run-id my-run --dataset hotpotqa --split dev --n 10",
  "python -m backend.eval.cli score --run-id my-run",
];

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; runs: RunSummary[] };

function isRun(value: unknown): value is RunSummary {
  return typeof value === "object" && value !== null && typeof (value as RunSummary).id === "string";
}

function RunFacts({ run }: { run: RunSummary }) {
  const parts: string[] = [];
  if (run.dataset) parts.push(run.dataset);
  if (typeof run.n === "number") parts.push(`${run.n} questions`);
  if (run.systems && run.systems.length > 0) parts.push(`systems: ${run.systems.join(", ")}`);
  const model = [run.agent_model, run.reasoning_effort ? `effort ${run.reasoning_effort}` : null].filter(Boolean);
  return (
    <>
      {parts.length > 0 && <p className="run-row__facts">{parts.join(", ")}</p>}
      {(model.length > 0 || run.judge_model) && (
        <p className="run-row__models">
          {model.length > 0 && <>Agent model {model.join(", ")}. </>}
          {run.judge_model && <>Judge model {run.judge_model}.</>}
        </p>
      )}
    </>
  );
}

export default function BenchmarksPage() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let live = true;
    listRuns()
      .then((runs) => {
        if (!live) return;
        if (!Array.isArray(runs)) setState({ kind: "error", message: UNEXPECTED_RESPONSE });
        else setState({ kind: "ready", runs: runs.filter(isRun) });
      })
      .catch((err: unknown) => {
        if (live) setState({ kind: "error", message: err instanceof Error ? err.message : UNEXPECTED_RESPONSE });
      });
    return () => {
      live = false;
    };
  }, []);

  return (
    <div className="page bench">
      <div className="page-head prose">
        <h1>Benchmarks</h1>
        <p className="lead">
          Each run compares the agent with the baselines on the same questions. Each score shows the mean and the 95%
          confidence interval. Dev runs are for tuning. Only test runs give final results.
        </p>
      </div>

      <section className="bench__runs" aria-labelledby="runs-title">
        <h2 id="runs-title" className="visually-hidden">
          Runs
        </h2>
        {state.kind === "loading" && (
          <p className="quiet" role="status">
            Loading the runs.
          </p>
        )}
        {state.kind === "error" && (
          <div className="banner banner--error" role="alert">
            <p className="banner__title">
              <span aria-hidden="true">✕</span> The run list did not load
            </p>
            <p>{state.message}</p>
            <p className="banner__note">Make sure that the server runs, then reload the page.</p>
          </div>
        )}
        {state.kind === "ready" && state.runs.length === 0 && (
          <div className="empty">
            <p className="empty__title">No scored runs yet</p>
            <p>To make a run, run these commands in the project folder. Then reload this page.</p>
            <pre className="empty__cmd">
              <code>{RUN_COMMANDS.join("\n")}</code>
            </pre>
          </div>
        )}
        {state.kind === "ready" && state.runs.length > 0 && (
          <ol className="run-list">
            {state.runs.map((run) => (
              <li key={run.id} className="run-row">
                <div className="run-row__main">
                  <p className="run-row__head">
                    <Link className="run-row__link" to={`/benchmarks/${encodeURIComponent(run.id)}`}>
                      {run.id}
                    </Link>
                    <SplitBadge split={run.split} />
                  </p>
                  <RunFacts run={run} />
                </div>
                {run.date && (
                  <time className="run-row__date num" dateTime={run.date}>
                    {shortDate(run.date)}
                  </time>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
