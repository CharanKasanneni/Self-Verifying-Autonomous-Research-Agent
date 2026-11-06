import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getRun, UNEXPECTED_RESPONSE } from "../api/client";
import type { RunDetail } from "../api/types";
import CIChart from "../components/CIChart";
import CostTable from "../components/CostTable";
import HypothesisTable from "../components/HypothesisTable";
import QuestionDrilldown from "../components/QuestionDrilldown";
import { SplitBadge } from "../components/StatusBadge";
import { METRICS, commonCount, metricRows, shortDate } from "../components/benchmarks";
import "./BenchmarksPage.css";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; run: RunDetail };

function isRunDetail(value: unknown): value is RunDetail {
  if (typeof value !== "object" || value === null) return false;
  const v = value as Record<string, unknown>;
  const scores = v.scores as Record<string, unknown> | null;
  return (
    typeof scores === "object" &&
    scores !== null &&
    typeof scores.systems === "object" &&
    scores.systems !== null &&
    typeof v.meta === "object" &&
    v.meta !== null &&
    Array.isArray(v.questions)
  );
}

function text(value: unknown): string | null {
  if (typeof value === "string" && value) return value;
  if (typeof value === "number") return String(value);
  return null;
}

/** The run facts as margin notes. */
function RunMeta({ run }: { run: RunDetail }) {
  const m = run.meta;
  const facts: [string, string | null][] = [
    ["Dataset", text(m.dataset) ?? text(run.scores.dataset)],
    ["Questions", text(m.n)],
    ["Agent model", text(m.agent_model)],
    ["Reasoning effort", text(m.reasoning_effort)],
    ["Judge model", text(m.judge_model) ?? text(run.scores.judge_model)],
    ["Seed", text(m.seed)],
    ["Date", text(m.date) ? shortDate(text(m.date)) : null],
  ];
  return (
    <dl className="run-meta">
      {facts
        .filter(([, v]) => v !== null)
        .map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
    </dl>
  );
}

export default function RunPage() {
  const { id = "" } = useParams();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let live = true;
    setState({ kind: "loading" });
    getRun(id)
      .then((run) => {
        if (!live) return;
        setState(isRunDetail(run) ? { kind: "ready", run } : { kind: "error", message: UNEXPECTED_RESPONSE });
      })
      .catch((err: unknown) => {
        if (live) setState({ kind: "error", message: err instanceof Error ? err.message : UNEXPECTED_RESPONSE });
      });
    return () => {
      live = false;
    };
  }, [id]);

  const run = state.kind === "ready" ? state.run : null;
  const split = run ? (text(run.meta.split) ?? text(run.scores.split)) : null;
  const charts = run
    ? METRICS.map((m) => ({ ...m, rows: metricRows(run.scores, m.key) })).filter((m) => m.rows.length > 0)
    : [];
  const common = run ? commonCount(run.scores) : null;
  const systems = run
    ? Array.isArray(run.meta.systems)
      ? run.meta.systems.filter((s): s is string => typeof s === "string")
      : Object.keys(run.scores.systems)
    : [];

  return (
    <div className="page page-grid run">
      <div className="main run__head page-head">
        <p className="run__back">
          <Link to="/benchmarks">All runs</Link>
        </p>
        <h1>Run {id}</h1>
        {split && (
          <p className="run__split">
            <SplitBadge split={split} />
          </p>
        )}
      </div>

      {run && (
        <aside className="rail run__rail" aria-label="Run facts">
          <RunMeta run={run} />
          <nav className="run__toc" aria-label="Parts of this page">
            <a href="#scores">Scores</a>
            <a href="#hypotheses">Hypotheses</a>
            <a href="#cost">Cost</a>
            <a href="#questions">Questions</a>
          </nav>
        </aside>
      )}

      <div className="main run__body">
        {state.kind === "loading" && (
          <p className="quiet" role="status">
            Loading the run.
          </p>
        )}
        {state.kind === "error" && (
          <div className="banner banner--error" role="alert">
            <p className="banner__title">
              <span aria-hidden="true">✕</span> The run did not load
            </p>
            <p>{state.message}</p>
            <p className="banner__note">
              Go to <Link to="/benchmarks">all runs</Link> and select a run from the list.
            </p>
          </div>
        )}
        {run && (
          <>
            <section id="scores" className="run__section" aria-labelledby="scores-title">
              <h2 id="scores-title">Scores</h2>
              <p className="run__note">
                Each row shows one system. The dot is the mean. The line is the 95% confidence interval from a bootstrap
                over the questions.{" "}
                {common !== null
                  ? `The charts use the ${common} questions that every system finished. The Cost table uses all results.`
                  : "The charts use all results of each system."}{" "}
                A metric with no data for any system is not shown.
              </p>
              {charts.length === 0 ? (
                <p className="quiet">This run has no scores to show.</p>
              ) : (
                <div className="run__charts">
                  {charts.map((c) => (
                    <CIChart key={c.key} title={c.label} rows={c.rows} />
                  ))}
                </div>
              )}
            </section>

            <section id="hypotheses" className="run__section" aria-labelledby="hyp-title">
              <h2 id="hyp-title">Hypotheses</h2>
              <p className="run__note">
                Each difference is agent minus the other system, paired by question. A verdict needs a 95% interval that
                does not include 0. H3 uses the absolute recall and false positive rate of the agent.
              </p>
              <HypothesisTable hypotheses={run.hypotheses} />
            </section>

            <section id="cost" className="run__section" aria-labelledby="cost-title">
              <h2 id="cost-title">Cost</h2>
              <p className="run__note">Latency uses only the questions that did not come from the cache.</p>
              <CostTable scores={run.scores} />
            </section>

            <section id="questions" className="run__section" aria-labelledby="q-title">
              <h2 id="q-title">Questions</h2>
              <QuestionDrilldown questions={run.questions} systems={systems} />
            </section>
          </>
        )}
      </div>
    </div>
  );
}
