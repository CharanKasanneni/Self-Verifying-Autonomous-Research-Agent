import { useId, useState } from "react";
import type { QuestionSystemResult, RunQuestion } from "../api/types";
import StatusBadge from "./StatusBadge";

interface QuestionDrilldownProps {
  questions: RunQuestion[];
  /** The order of the systems. Systems that are not in this list come after. */
  systems: string[];
}

function systemOrder(q: RunQuestion, systems: string[]): string[] {
  const extra = Object.keys(q.systems ?? {}).filter((s) => !systems.includes(s));
  return [...systems, ...extra];
}

function hasError(q: RunQuestion): boolean {
  return Object.values(q.systems ?? {}).some((r) => r?.status === "error");
}

function SystemResult({ name, result }: { name: string; result: QuestionSystemResult | undefined }) {
  if (!result) {
    return (
      <section className="drill__system">
        <h4 className="drill__system-name">{name}</h4>
        <p className="quiet">No result for this question.</p>
      </section>
    );
  }
  const isError = result.status === "error";
  const short = result.short_answer?.trim() ?? "";
  const full = result.answer?.trim() ?? "";
  return (
    <section className={isError ? "drill__system drill__system--error" : "drill__system"}>
      <h4 className="drill__system-name">
        {name} <StatusBadge status={result.status ?? null} />
      </h4>
      {isError && (
        <div className="banner banner--error">
          <p className="banner__title">
            <span aria-hidden="true">✕</span> Error: the system gave no answer
          </p>
          <p className="drill__error-text">{result.error || "The result file has no error text."}</p>
        </div>
      )}
      {short && (
        <p className="drill__answer">
          <span className="drill__key">Short answer</span> {short}
        </p>
      )}
      {full && full !== short && (
        <div className="drill__full">
          <span className="drill__key">Full answer</span>
          <p className="drill__full-text">{full}</p>
        </div>
      )}
      {!isError && !short && !full && <p className="quiet">The answer is empty.</p>}
      {result.claims.length > 0 && (
        <ul className="drill__claims">
          {result.claims.map((c, i) => (
            <li key={i}>
              <StatusBadge status={c.label} />
              <span className="drill__claim-text">{c.text ?? "(No claim text)"}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The results for each question: the question, the gold answers, and the answer of each system. */
export default function QuestionDrilldown({ questions, systems }: QuestionDrilldownProps) {
  const [errorsOnly, setErrorsOnly] = useState(false);
  const filterId = useId();
  const errorCount = questions.filter(hasError).length;
  const shown = errorsOnly ? questions.filter(hasError) : questions;

  if (questions.length === 0) return <p className="quiet">This run has no stored questions.</p>;

  return (
    <div className="drill">
      <div className="drill__bar">
        <p className="num">
          {questions.length} questions. {errorCount === 0 ? "No question has an error." : `${errorCount} with an error.`}
        </p>
        {errorCount > 0 && (
          <label className="drill__filter" htmlFor={filterId}>
            <input id={filterId} type="checkbox" checked={errorsOnly} onChange={(e) => setErrorsOnly(e.target.checked)} />
            Show only questions with an error
          </label>
        )}
      </div>
      <ol className="drill__list">
        {shown.map((q) => {
          const order = systemOrder(q, systems);
          return (
            <li key={q.id} className="drill__item">
              <details>
                <summary>
                  <span className="drill__q">{q.question ?? q.id}</span>
                  <span className="drill__statuses">
                    {order.map((s) => (
                      <span key={s} className="drill__status">
                        <span className="drill__status-name">{s}</span>
                        <StatusBadge status={q.systems?.[s]?.status ?? "No result"} />
                      </span>
                    ))}
                  </span>
                </summary>
                <div className="drill__body">
                  <p className="drill__gold">
                    <span className="drill__key">Gold answers</span>{" "}
                    {q.gold_answers && q.gold_answers.length > 0 ? q.gold_answers.join("; ") : "Not stored for this run."}
                  </p>
                  <p className="drill__id">Example id {q.id}</p>
                  {order.map((s) => (
                    <SystemResult key={s} name={s} result={q.systems?.[s]} />
                  ))}
                </div>
              </details>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
