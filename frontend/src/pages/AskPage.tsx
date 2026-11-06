import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { BAD_QUESTION, CONNECTION_LOST, MAX_CHARS, askStream, getConfig } from "../api/client";
import type { AnswerDict, Depth, StepEvent } from "../api/types";
import AnswerView from "../components/AnswerView";
import ThinkingWord from "../components/ThinkingWord";
import Timeline from "../components/Timeline";
import "./AskPage.css";

const DEPTHS: { value: Depth; label: string; hint: string }[] = [
  { value: "quick", label: "Quick", hint: "Fewer sources. The answer comes fastest." },
  { value: "standard", label: "Standard", hint: "A balance of sources and time." },
  { value: "deep", label: "Deep", hint: "More sources and more checks. This takes longest." },
];

export const PAGE_FAILED = "The page could not show the result. Ask the question again.";

/** What the user can do after an error. Null when the message already tells it. */
export function errorNote(message: string): string | null {
  const notes: [(m: string) => boolean, string | null][] = [
    [(m) => m === PAGE_FAILED, null],
    [(m) => m === CONNECTION_LOST, "Make sure that the server runs and that the network works. Then click Ask again."],
    [(m) => m === BAD_QUESTION, `Change the question so that it has 1 to ${MAX_CHARS} characters. Then click Ask again.`],
    [(m) => m.startsWith("One question at a time"), "Wait until the other question is finished. Then click Ask again."],
    [
      (m) => m.startsWith("Read-only mode"),
      "This copy of the app does not answer questions. Go to Benchmarks to see the stored results.",
    ],
    [(m) => m.startsWith("Internal error"), "Click Ask again. If the error occurs again, read the server log."],
    [(m) => m.startsWith("The server sent HTTP"), "Make sure that the server runs. Then click Ask again."],
    [(m) => /try again later/i.test(m), "Wait some minutes. Then click Ask again."],
  ];
  const hit = notes.find(([test]) => test(message));
  return hit ? hit[1] : "Read the message. Then click Ask again.";
}

type Phase = "idle" | "running" | "done" | "error" | "stopped";

export default function AskPage() {
  const [question, setQuestion] = useState("");
  const [depth, setDepth] = useState<Depth>("standard");
  const [readOnly, setReadOnly] = useState(false);
  // The Ask button stays off until the config loads (or fails), so that a read-only copy never sends.
  const [configReady, setConfigReady] = useState(false);
  const [phase, setPhase] = useState<Phase>("idle");
  const [asked, setAsked] = useState("");
  const [steps, setSteps] = useState<StepEvent[]>([]);
  const [result, setResult] = useState<AnswerDict | null>(null);
  const [error, setError] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const controllerRef = useRef<AbortController | null>(null);
  const askRef = useRef<HTMLButtonElement>(null);
  const qId = useId();
  const countId = useId();
  const noticeId = useId();

  // Read the config once. If it does not load, the form stays on: the server refuses a bad request.
  useEffect(() => {
    let live = true;
    getConfig()
      .then((c) => {
        if (live && c && c.read_only === true) setReadOnly(true);
      })
      .catch(() => undefined)
      .finally(() => {
        if (live) setConfigReady(true);
      });
    return () => {
      live = false;
    };
  }, []);

  // Leaving the page stops the request.
  useEffect(() => () => controllerRef.current?.abort(), []);

  const running = phase === "running";
  const trimmed = question.trim();
  const tooLong = question.length > MAX_CHARS;
  const canAsk = configReady && !readOnly && !running && trimmed.length > 0 && !tooLong;

  // After Stop, the Stop button goes away. Put the focus on the Ask button, not on the page body.
  useEffect(() => {
    if (phase === "stopped") askRef.current?.focus();
  }, [phase]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canAsk) return;
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const started = performance.now();
    let lastElapsed = 0;

    setAsked(trimmed);
    setSteps([]);
    setResult(null);
    setError("");
    setPhase("running");

    const current = () => controllerRef.current === controller && !controller.signal.aborted;
    try {
      await askStream(
        trimmed,
        depth,
        {
          onStep(s) {
            if (!current()) return;
            lastElapsed = s.elapsed_s;
            setSteps((prev) => [...prev, s]);
          },
          onResult(r) {
            if (!current()) return;
            setElapsed(lastElapsed > 0 ? lastElapsed : (performance.now() - started) / 1000);
            setResult(r);
            setPhase("done");
          },
          onError(message) {
            if (!current()) return;
            setError(message);
            setPhase("error");
          },
        },
        controller.signal,
      );
    } catch {
      if (current()) {
        controller.abort();
        setError(PAGE_FAILED);
        setPhase("error");
      }
      return;
    }
    // The stream can end with no handler call, for example after a stop.
    if (current()) setPhase((p) => (p === "running" ? "error" : p));
  }

  function onStop() {
    controllerRef.current?.abort();
    controllerRef.current = null;
    setPhase("stopped");
  }

  const depthHint = DEPTHS.find((d) => d.value === depth)?.hint ?? "";
  const note = phase === "error" ? errorNote(error || CONNECTION_LOST) : null;
  const started = phase !== "idle";

  const currentStep = steps.length > 0 ? steps[steps.length - 1].step : null;

  return (
    <div className="page ask">
      <div className="ask__form-col">
        <div className="page-head">
          <h1>Ask a question</h1>
          <p className="lead prose">
            The agent finds sources, writes short claims, and checks each claim against the sources. If the evidence is
            not sufficient, it does not give an answer.
          </p>
        </div>

        <form className="ask-form" onSubmit={onSubmit} aria-describedby={readOnly ? noticeId : undefined}>
          {readOnly && (
            <p className="banner banner--notice" id={noticeId} role="status">
              This copy of the app is read-only. You cannot ask questions here. Go to{" "}
              <Link to="/benchmarks">Benchmarks</Link> to see the stored results.
            </p>
          )}
          <label className="ask-form__label" htmlFor={qId}>
            Your question
          </label>
          <textarea
            id={qId}
            className="ask-form__question"
            rows={3}
            value={question}
            maxLength={MAX_CHARS}
            disabled={readOnly}
            placeholder="For example: Which country hosted the first Winter Olympics?"
            aria-describedby={countId}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              // Ctrl+Enter or Cmd+Enter sends the question.
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <div className="ask-form__row">
            <fieldset className="depth" disabled={readOnly}>
              <legend className="depth__legend">Depth</legend>
              <div className="depth__options">
                {DEPTHS.map((d) => (
                  <label key={d.value} className="depth__option">
                    <input
                      type="radio"
                      name="depth"
                      value={d.value}
                      checked={depth === d.value}
                      onChange={() => setDepth(d.value)}
                    />
                    <span>{d.label}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="ask-form__actions">
              <span id={countId} className={tooLong ? "ask-form__count is-over num" : "ask-form__count num"}>
                {question.length} of {MAX_CHARS} characters
              </span>
              {running ? (
                <button type="button" className="button button--quiet" onClick={onStop}>
                  Stop
                </button>
              ) : null}
              <button ref={askRef} type="submit" className="button" disabled={!canAsk}>
                {running ? "Asking" : "Ask"}
              </button>
            </div>
          </div>
          <p className="ask-form__hint">{depthHint}</p>
          {started && (
            <section className="ask-steps" aria-label="Agent progress">
              <Timeline steps={steps} running={running} />
            </section>
          )}
        </form>
      </div>

      <div className="ask__out">
        {phase === "error" && (
          <div className="banner banner--error" role="alert">
            <p className="banner__title">
              <span aria-hidden="true">✕</span> The question did not get an answer
            </p>
            <p>{error || "Connection lost"}</p>
            {note && <p className="banner__note">{note}</p>}
          </div>
        )}
        {phase === "stopped" && (
          <p className="quiet" role="status">
            You stopped the question. Click Ask to send it again.
          </p>
        )}
        {running && (
          <div className="sheet sheet--pending" aria-busy="true">
            <p className="answer__title answer__title--pending">{asked}</p>
            <ThinkingWord key={currentStep ?? "start"} step={currentStep} />
          </div>
        )}
        {phase === "done" && result && <AnswerView question={asked} result={result} elapsedS={elapsed} />}
      </div>
    </div>
  );
}
