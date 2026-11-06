import { afterEach, expect, test, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  listRuns: vi.fn(),
}));

import { listRuns } from "../api/client";
import BenchmarksPage, { RUN_COMMANDS } from "./BenchmarksPage";

const listMock = vi.mocked(listRuns);

function renderPage() {
  return render(
    <MemoryRouter>
      <BenchmarksPage />
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.clearAllMocks();
});

test("run list shows dev badge and empty state with the run command", async () => {
  listMock.mockResolvedValue([
    {
      id: "hotpotqa-dev-low",
      dataset: "hotpotqa",
      split: "dev",
      agent_model: "openai/gpt-oss-120b",
      reasoning_effort: "low",
      judge_model: "gemini-3.5-flash-lite",
      n: 10,
      systems: ["agent", "single_pass", "agentic_rag"],
      date: "2026-10-29T15:10:15+00:00",
    },
    {
      id: "fever-test",
      dataset: "fever",
      split: "test",
      agent_model: null,
      reasoning_effort: null,
      judge_model: null,
      n: null,
      systems: null,
      date: null,
    },
  ]);
  const first = renderPage();
  const items = await screen.findAllByRole("listitem");
  expect(items).toHaveLength(2);
  const dev = items[0];
  expect(within(dev).getByRole("link", { name: "hotpotqa-dev-low" })).toHaveAttribute(
    "href",
    "/benchmarks/hotpotqa-dev-low",
  );
  expect(within(dev).getByText("Dev — for tuning, not final results")).toBeInTheDocument();
  expect(dev).toHaveTextContent("hotpotqa, 10 questions, systems: agent, single_pass, agentic_rag");
  expect(dev).toHaveTextContent("2026-10-29");
  expect(within(items[1]).getByText("Test")).toBeInTheDocument();
  expect(within(items[1]).queryByText(/for tuning/)).not.toBeInTheDocument();
  first.unmount();

  listMock.mockResolvedValue([]);
  renderPage();
  expect(await screen.findByText("No scored runs yet")).toBeInTheDocument();
  const code = document.querySelector(".empty__cmd code") as HTMLElement;
  expect(code.textContent).toBe(RUN_COMMANDS.join("\n"));
  expect(code.textContent).toContain("python -m backend.eval.cli run --run-id");
});

test("a list that does not load shows the error", async () => {
  listMock.mockRejectedValue(new Error("The server sent HTTP 500."));
  renderPage();
  expect(await screen.findByRole("alert")).toHaveTextContent("The server sent HTTP 500.");
});
