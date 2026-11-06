import { useCallback, useMemo, useState } from "react";
import type { AnswerDict } from "../api/types";
import Citation, { type CiteAction } from "./Citation";
import ClaimTable from "./ClaimTable";
import PassageText from "./PassageText";
import SourceRef from "./SourceRef";
import StatusBadge from "./StatusBadge";
import { formatSeconds } from "./Timeline";
import { numberSources, parseAnswer, type NumberedSource } from "./citations";

const TIME_LIMIT = "time limit";

interface AnswerViewProps {
  question: string;
  result: AnswerDict;
  /** Seconds from the start of the request to the result. */
  elapsedS: number;
}

function ReasonNote({ result }: { result: AnswerDict }) {
  if (!result.reason) return null;
  if (result.reason === TIME_LIMIT) {
    return (
      <p className="banner__note">
        The run stopped at the time limit. The page shows only the claims that the agent checked before the stop. To
        get a full answer, ask again with less depth or ask a narrower question.
      </p>
    );
  }
  return <p className="banner__note">Reason: {result.reason}.</p>;
}

/** The answer sheet: the status, the question as the title, the cited answer, the claims, and the sources. */
export default function AnswerView({ question, result, elapsedS }: AnswerViewProps) {
  const lines = useMemo(() => parseAnswer(result.answer ?? ""), [result.answer]);
  const sources = useMemo(() => numberSources(result, lines), [result, lines]);
  const byId = useMemo(() => new Map(sources.map((s) => [s.id, s])), [sources]);
  // A click pins one popover. The mouse opens another one on hover, and the pinned one stays open.
  const [cite, setCite] = useState<{ pinned: string | null; hover: string | null }>({ pinned: null, hover: null });

  const onCite = useCallback((key: string, action: CiteAction) => {
    setCite((prev) => {
      switch (action) {
        case "enter":
          return { ...prev, hover: key };
        case "leave":
          return prev.hover === key ? { ...prev, hover: null } : prev;
        case "click":
          // A click pins the popover. A second click on a pinned number closes it.
          return prev.pinned === key ? { pinned: null, hover: null } : { pinned: key, hover: prev.hover };
        case "close":
          return {
            pinned: prev.pinned === key ? null : prev.pinned,
            hover: prev.hover === key ? null : prev.hover,
          };
      }
    });
  }, []);

  const abstained = result.status === "abstained";
  const showAnswer = !abstained && result.status !== "error" && lines.length > 0;
  const providers = result.provider_used.length > 0 ? result.provider_used.join(", ") : "None";

  return (
    <article className="sheet answer" aria-labelledby="answer-title">
      <header className="answer__head">
        <StatusBadge status={result.status} />
        <h2 id="answer-title" className="answer__title">
          {question}
        </h2>
      </header>

      {abstained && (
        <div className="banner banner--abstained" role="status">
          <p className="banner__title">
            <span aria-hidden="true">–</span> Not enough evidence
          </p>
          <p>The agent did not find sources that support an answer. It gives no answer, so that it does not guess.</p>
          <ReasonNote result={result} />
        </div>
      )}

      {result.status === "error" && (
        <div className="banner banner--error" role="status">
          <p className="banner__title">
            <span aria-hidden="true">✕</span> The agent stopped with an error
          </p>
          <p>The run gave no answer. Ask the question again.</p>
        </div>
      )}

      {!abstained && result.reason && (
        <div className="banner banner--partial" role="status">
          <ReasonNote result={result} />
        </div>
      )}

      {showAnswer && (
        <section className="answer__section" aria-labelledby="answer-text">
          <h3 id="answer-text">Answer</h3>
          <p className="answer__abstract">
            {lines.map((line, i) => (
              <span key={i} className="answer__claim">
                {line.text}
                {line.ids.map((id, j) => {
                  const s = byId.get(id);
                  if (!s) return null;
                  const key = `${i}-${j}`;
                  return (
                    <Citation
                      key={key}
                      source={s}
                      open={cite.pinned === key || cite.hover === key}
                      onAction={(action) => onCite(key, action)}
                    />
                  );
                })}{" "}
              </span>
            ))}
          </p>
        </section>
      )}

      {result.claims.length > 0 && (
        <section className="answer__section" aria-labelledby="answer-claims">
          <h3 id="answer-claims">Claims and checks</h3>
          <ClaimTable claims={result.claims} sources={sources} />
        </section>
      )}

      {result.contradictions.length > 0 && (
        <section className="answer__section" aria-labelledby="answer-contra">
          <h3 id="answer-contra">Contradictions</h3>
          <ul className="contra-list">
            {result.contradictions.map((c, i) => (
              <li key={i} className="contra">
                <p className="contra__desc">{c.description}</p>
                <div className="contra__pair">
                  <ContraSide label="Source A" id={c.a} source={byId.get(c.a)} />
                  <ContraSide label="Source B" id={c.b} source={byId.get(c.b)} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {sources.length > 0 && (
        <section className="answer__section" aria-labelledby="answer-sources">
          <h3 id="answer-sources">Sources</h3>
          <ol className="notes">
            {sources.map((s) => (
              <li key={s.id}>
                <SourceRef source={s} showNumber={false} />
              </li>
            ))}
          </ol>
        </section>
      )}

      <footer className="answer__foot">
        <dl className="colophon">
          <div>
            <dt>Search providers</dt>
            <dd>{providers}</dd>
          </div>
          <div>
            <dt>LLM calls</dt>
            <dd className="num">{result.llm_calls}</dd>
          </div>
          <div>
            <dt>Time</dt>
            <dd className="num">{formatSeconds(elapsedS)}</dd>
          </div>
        </dl>
      </footer>
    </article>
  );
}

function ContraSide({ label, id, source }: { label: string; id: string; source: NumberedSource | undefined }) {
  return (
    <div className="contra__side">
      <p className="contra__label">{label}</p>
      {source ? (
        <>
          <SourceRef source={source} />
          <PassageText text={source.text} />
        </>
      ) : (
        <p className="quiet">Passage id {id}</p>
      )}
    </div>
  );
}
