import { afterEach, expect, test, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import type { HypothesisRow, RunDetail } from "../api/types";

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  getRun: vi.fn(),
}));

import { getRun } from "../api/client";
import RunPage from "./RunPage";

const getRunMock = vi.mocked(getRun);

const ci = (mean: number, low: number, high: number, n: number) => ({ mean, low, high, n });

/** A short copy of runs/hotpotqa-dev-low (the scores and the hypothesis inputs). */
function hotpotRun(): RunDetail {
  const sys = (em: number, wrong: number) => ({
    n: 10,
    exact_match: ci(em, em - 0.3, em + 0.3, 10),
    f1: ci(0.7, 0.46, 0.93, 10),
    correct_abstain: null,
    wrong_abstain: ci(wrong, 0, wrong + 0.3, 10),
    hallucination: ci(0, 0, 0, 8),
    contradiction_recall: null,
    contradiction_fp: null,
    llm_calls: ci(5.2, 5.0, 5.5, 10),
    cache_hit_share: ci(0.083, 0, 0.25, 10),
    wall_s: ci(100.382, 93.86, 106.92, 9),
    llm_latency_s: ci(4.712, 4.08, 5.39, 9),
  });
  const paired = {
    exact_match: ci(0.1, 0, 0.3, 10),
    hallucination: ci(0, 0, 0, 8),
    correct_abstain: null,
    wrong_abstain: ci(-0.2, -0.5, 0, 10),
    contradiction_recall: null,
  };
  return {
    scores: {
      dataset: "hotpotqa",
      split: "dev",
      judge_model: "gemini-3.5-flash-lite",
      systems: { agent: sys(0.6, 0), single_pass: sys(0.5, 0.2), agentic_rag: sys(0.5, 0.2) },
      paired: { single_pass: paired, agentic_rag: paired },
    },
    meta: {
      dataset: "hotpotqa",
      split: "dev",
      n: 2,
      systems: ["agent", "single_pass", "agentic_rag"],
      agent_model: "openai/gpt-oss-120b",
      date: "2026-10-29T15:10:15+00:00",
    },
    questions: [
      {
        id: "q1",
        question: "Where is Purcell?",
        gold_answers: ["Doniphan County, Kansas", "Kansas"],
        systems: {
          agent: {
            status: "answered",
            answer: "Purcell is in Doniphan County. [p1]",
            short_answer: "Doniphan County, Kansas",
            claims: [{ text: "Purcell is in Doniphan County.", label: "supported", sources: ["p1"] }],
            error: null,
          },
          single_pass: {
            status: "error",
            answer: null,
            short_answer: null,
            claims: [],
            error: "LLMFormatError: bad JSON",
          },
          agentic_rag: {
            status: "abstained",
            answer: "Insufficient evidence.",
            short_answer: "",
            claims: [],
            error: null,
          },
        },
      },
      {
        id: "q2",
        question: "Who wrote it?",
        gold_answers: null,
        systems: {},
      },
    ],
  };
}

function renderRun(id = "hotpotqa-dev-low") {
  return render(
    <MemoryRouter initialEntries={[`/benchmarks/${id}`]}>
      <Routes>
        <Route path="/benchmarks/:id" element={<RunPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.clearAllMocks();
});

test("shows one chart for each metric with data, in order, and the dev badge", async () => {
  getRunMock.mockResolvedValue(hotpotRun());
  renderRun();
  expect(await screen.findByRole("heading", { name: "Scores" })).toBeInTheDocument();
  expect(getRunMock).toHaveBeenCalledWith("hotpotqa-dev-low");
  expect(screen.getByRole("heading", { level: 1, name: "Run hotpotqa-dev-low" })).toBeInTheDocument();
  expect(screen.getByText("Dev — for tuning, not final results")).toBeInTheDocument();
  const titles = Array.from(document.querySelectorAll(".ci-chart__title")).map((h) => h.textContent);
  expect(titles).toEqual(["Exact match", "F1", "Wrong abstain (lower is better)", "Hallucination (lower is better)"]);
});

test("hides metrics with no data", async () => {
  getRunMock.mockResolvedValue(hotpotRun());
  renderRun();
  await screen.findByRole("heading", { name: "Scores" });
  // correct_abstain is null for all systems.
  expect(screen.queryByRole("heading", { name: "Correct abstain" })).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Contradiction recall" })).not.toBeInTheDocument();
});

function hyp(id: string, other: string, verdict: string, over: Partial<HypothesisRow> = {}): HypothesisRow {
  return {
    id,
    metric: id === "H1" ? "Hallucination rate" : id === "H2" ? "Correct-abstain rate" : "Contradiction recall",
    comparison: `agent - ${other}`,
    better: id === "H1" ? "lower" : "higher",
    diff: null,
    uses_guard: id === "H2",
    guard: null,
    verdict,
    ...over,
  };
}

test("hypothesis table shows verdicts", async () => {
  // The verdicts come from the server. The page does not compute them.
  const run = hotpotRun();
  run.hypotheses = [
    hyp("H1", "single_pass", "supported", { diff: ci(-0.3, -0.5, -0.1, 8) }),
    hyp("H1", "agentic_rag", "inconclusive", { diff: ci(0, 0, 0, 8) }),
    hyp("H2", "single_pass", "not supported (abstains on answerable questions)", {
      diff: ci(0.4, 0.1, 0.7, 10),
      guard: ci(0.2, 0.05, 0.4, 10),
    }),
    hyp("H2", "agentic_rag", "no data", { guard: ci(-0.2, -0.5, 0, 10) }),
    hyp("H3", "agent_no_verify", "no data"),
  ];
  getRunMock.mockResolvedValue(run);
  renderRun();
  const section = (await screen.findByRole("heading", { name: "Hypotheses" })).parentElement as HTMLElement;
  const rows = within(within(section).getByRole("table"))
    .getAllByRole("row")
    .slice(1) as HTMLTableRowElement[];
  expect(rows.map((r) => [r.cells[0].textContent, r.cells[2].textContent, r.cells[7].textContent])).toEqual([
    ["H1", "agent - single_pass", "✓Supported"],
    ["H1", "agent - agentic_rag", "~Inconclusive"],
    ["H2", "agent - single_pass", "✕Not supported (abstains on answerable questions)"],
    ["H2", "agent - agentic_rag", "–No data"],
    ["H3", "agent - agent_no_verify", "–No data"],
  ]);
  expect(rows[0]).toHaveTextContent("-0.300 [-0.50, -0.10]");
  // The wrong-abstain column: the guard for H2, "-" for the other rows.
  expect(rows.map((r) => r.cells[6].textContent)).toEqual([
    "-",
    "-",
    "0.200 [0.05, 0.40]",
    "-0.200 [-0.50, 0.00]",
    "-",
  ]);
  expect(screen.getByRole("region", { name: "Hypotheses and verdicts" })).toHaveAttribute("tabindex", "0");
});

test("a missing or bad hypotheses field does not break the page", async () => {
  getRunMock.mockResolvedValue(hotpotRun()); // No hypotheses field.
  const first = renderRun();
  expect(await screen.findByText(/sent no hypothesis rows/)).toBeInTheDocument();
  first.unmount();

  const run = hotpotRun() as unknown as Record<string, unknown>;
  run.hypotheses = [{ id: "H1", diff: { mean: "x" } }, "bad"];
  getRunMock.mockResolvedValue(run as unknown as RunDetail);
  renderRun();
  const section = (await screen.findByRole("heading", { name: "Hypotheses" })).parentElement as HTMLElement;
  const rows = within(within(section).getByRole("table")).getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2);
  expect(rows[0]).toHaveTextContent("n/a");
  expect(within(rows[0]).getByText("No data")).toBeInTheDocument();
  expect(within(rows[1]).getByText("No data")).toBeInTheDocument();
});

test("charts use the questions that every system finished", async () => {
  const run = hotpotRun();
  const agent = { ...run.scores.systems.agent, exact_match: ci(0.9, 0.8, 1.0, 7) };
  run.scores.common = { ids: ["a", "b", "c", "d", "e", "f", "g"], systems: { agent } };
  getRunMock.mockResolvedValue(run);
  renderRun();
  await screen.findByRole("heading", { name: "Scores" });
  expect(screen.getByText(/use the 7 questions that every system finished/)).toBeInTheDocument();
  // Only the agent is in common.systems, so each chart has one row, with the common value.
  const chart = screen.getByRole("heading", { name: "Exact match" }).closest("figure") as HTMLElement;
  expect(chart.querySelectorAll("[data-system]")).toHaveLength(1);
  expect(chart).toHaveTextContent("0.900 [0.80, 1.00]");
  // The cost table still uses all results of each system.
  const cost = (screen.getByRole("heading", { name: "Cost" }).parentElement as HTMLElement).querySelectorAll(
    "tbody tr",
  );
  expect(cost).toHaveLength(3);
});

test("charts use all results when common has no systems", async () => {
  const run = hotpotRun();
  run.scores.common = { ids: [], systems: {} };
  getRunMock.mockResolvedValue(run);
  renderRun();
  await screen.findByRole("heading", { name: "Scores" });
  expect(screen.getByText(/The charts use all results of each system/)).toBeInTheDocument();
  const chart = screen.getByRole("heading", { name: "Exact match" }).closest("figure") as HTMLElement;
  expect(chart.querySelectorAll("[data-system]")).toHaveLength(3);
});

test("cost table shows the report columns", async () => {
  getRunMock.mockResolvedValue(hotpotRun());
  renderRun();
  const section = (await screen.findByRole("heading", { name: "Cost" })).parentElement as HTMLElement;
  const table = within(section).getByRole("table");
  const head = within(table).getAllByRole("columnheader").map((h) => h.textContent);
  expect(head).toEqual(["System", "LLM calls", "Cache-hit share", "Wall time (s)", "LLM latency (s)", "n", "n (uncached)"]);
  const agentRow = within(table).getByRole("rowheader", { name: "agent" }).closest("tr") as HTMLElement;
  expect(agentRow).toHaveTextContent("5.200 [5.00, 5.50]");
  expect(agentRow).toHaveTextContent("100.382 [93.86, 106.92]");
});

test("drill-down shows question, gold answers, each system answer, ERROR marked", async () => {
  getRunMock.mockResolvedValue(hotpotRun());
  renderRun();
  const section = (await screen.findByRole("heading", { name: "Questions" })).parentElement as HTMLElement;
  expect(section).toHaveTextContent("2 questions. 1 with an error.");
  const item = within(section).getByText("Where is Purcell?").closest("li") as HTMLElement;
  expect(item).toHaveTextContent("Doniphan County, Kansas; Kansas");
  expect(item).toHaveTextContent("Short answer Doniphan County, Kansas");
  expect(within(item).getByText("Purcell is in Doniphan County.")).toBeInTheDocument();
  expect(within(item).getAllByText("Error").length).toBeGreaterThanOrEqual(1);
  expect(within(item).getByText("LLMFormatError: bad JSON")).toBeInTheDocument();
  expect(within(item).getByText(/Error: the system gave no answer/)).toBeInTheDocument();
  expect(within(item).getAllByText("Abstained").length).toBeGreaterThanOrEqual(1);

  const other = within(section).getByText("Who wrote it?").closest("li") as HTMLElement;
  expect(other).toHaveTextContent("Not stored for this run.");
  expect(within(other).getAllByText("No result for this question.")).toHaveLength(3);

  fireEvent.click(within(section).getByLabelText("Show only questions with an error"));
  expect(within(section).queryByText("Who wrote it?")).not.toBeInTheDocument();
  expect(within(section).getByText("Where is Purcell?")).toBeInTheDocument();
});

test("a run that does not load shows the error and keeps the title", async () => {
  getRunMock.mockRejectedValue(new Error("Not found."));
  renderRun("missing");
  expect(await screen.findByRole("alert")).toHaveTextContent("Not found.");
  expect(screen.getByRole("heading", { level: 1, name: "Run missing" })).toBeInTheDocument();
});
