import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { AnswerDict, StepEvent } from "../api/types";
import type { AskHandlers } from "../api/client";

vi.mock("../api/client", async (orig) => ({
  ...(await orig<typeof import("../api/client")>()),
  askStream: vi.fn(),
  getConfig: vi.fn(),
}));

import { BAD_QUESTION, CONNECTION_LOST, askStream, getConfig } from "../api/client";
import AskPage, { PAGE_FAILED, errorNote } from "./AskPage";
import { THINKING_WORDS, WORD_MS, wordsFor } from "../components/ThinkingWord";

const askMock = vi.mocked(askStream);
const configMock = vi.mocked(getConfig);

function step(name: string, claims = 0, passages = 0, elapsed = 1): StepEvent {
  return { step: name, claims, passages, elapsed_s: elapsed };
}

function answer(over: Partial<AnswerDict> = {}): AnswerDict {
  return {
    status: "answered",
    answer: "Paris is the capital of France. [p1]\nIt is on the Seine. [p2,p1]",
    claims: [
      { text: "Paris is the capital of France.", label: "supported", sources: ["p1"] },
      { text: "It is on the Seine.", label: "not_supported", sources: ["p2", "p1"] },
    ],
    sources: [
      {
        id: "p1",
        title: "Paris - Wikipedia",
        url: "https://en.wikipedia.org/wiki/Paris",
        text: "Paris is the capital and largest city of France.",
      },
      {
        id: "p2",
        title: "Seine river",
        url: "https://example.org/seine",
        text: "The Seine flows through Paris.\nIt is 777 km long.",
      },
    ],
    contradictions: [],
    provider_used: ["wikipedia", "openalex"],
    llm_calls: 7,
    ...over,
  };
}

/** Make askStream send these steps, then call `end` with the handlers. */
function streamWith(steps: StepEvent[], end: (h: AskHandlers) => void) {
  askMock.mockImplementation(async (_q, _d, h) => {
    for (const s of steps) h.onStep(s);
    end(h);
  });
}

function renderPage() {
  return render(
    <MemoryRouter>
      <AskPage />
    </MemoryRouter>,
  );
}

async function ask(text = "What is the capital of France?") {
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: text } });
  // The Ask button turns on when the config has loaded.
  await waitFor(() => expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled());
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
  });
}

beforeEach(() => {
  configMock.mockResolvedValue({ read_only: false, search_providers: ["wikipedia"] });
});

afterEach(() => {
  vi.clearAllMocks();
});

test("timeline shows a row for each step with plain labels", async () => {
  const names = ["plan", "research", "gaps", "research", "write", "verify", "finalize", "mystery"];
  streamWith(
    names.map((n, i) => step(n, i, i * 3, i + 0.5)),
    (h) => h.onResult(answer()),
  );
  renderPage();
  await ask();
  const list = screen.getByRole("list", { name: "Agent steps" });
  expect(list).toHaveAttribute("aria-live", "polite");
  const rows = within(list).getAllByRole("listitem");
  expect(rows.map((r) => r.querySelector(".timeline__name")?.textContent)).toEqual([
    "Planning",
    "Searching sources",
    "Checking for gaps",
    "Searching sources",
    "Writing claims",
    "Reviewer checking claims",
    "Done",
    "mystery",
  ]);
  expect(rows[1]).toHaveTextContent("1 claim, 3 passages, 1.5 s");
});

test("the current step has the mark while the agent runs", async () => {
  askMock.mockImplementation(async (_q, _d, h) => {
    h.onStep(step("plan"));
    h.onStep(step("research"));
    await new Promise(() => undefined); // The stream stays open.
  });
  renderPage();
  await ask();
  const rows = within(screen.getByRole("list", { name: "Agent steps" })).getAllByRole("listitem");
  expect(rows[1]).toHaveAttribute("aria-current", "step");
  expect(rows[1].querySelector(".mark")).not.toBeNull();
  expect(rows[0].querySelector(".mark")).toBeNull();
  expect(screen.getByRole("button", { name: "Asking" })).toBeDisabled();
});

test("before Ask there is no step list; while the agent works a word of the current step shows", async () => {
  askMock.mockImplementation(async (_q, _d, h) => {
    h.onStep(step("plan"));
    h.onStep(step("research"));
    await new Promise(() => undefined); // The stream stays open.
  });
  const { container } = renderPage();
  expect(screen.queryByRole("list", { name: "Agent steps" })).toBeNull();
  expect(screen.queryByText(/how the agent works/i)).toBeNull();
  expect(container.querySelector(".thinking")).toBeNull();
  await ask();
  const thinking = container.querySelector(".thinking");
  expect(thinking).toHaveAttribute("aria-hidden", "true");
  expect(THINKING_WORDS.research.map((w) => `${w}…`)).toContain(thinking?.textContent);
});

test("the thinking word changes every WORD_MS and goes away with the answer", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    let handlers: AskHandlers | null = null;
    askMock.mockImplementation(async (_q, _d, h) => {
      h.onStep(step("write"));
      handlers = h;
      await new Promise(() => undefined);
    });
    const { container } = renderPage();
    await ask();
    const word = () => container.querySelector(".thinking")?.textContent;
    expect(word()).toBe(`${THINKING_WORDS.write[0]}…`);
    act(() => {
      vi.advanceTimersByTime(WORD_MS);
    });
    expect(word()).toBe(`${THINKING_WORDS.write[1]}…`);
    act(() => handlers!.onResult(answer()));
    expect(container.querySelector(".thinking")).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

test("the thinking word starts at the first word of the new set when the step changes", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    let handlers: AskHandlers | null = null;
    askMock.mockImplementation(async (_q, _d, h) => {
      h.onStep(step("research"));
      handlers = h;
      await new Promise(() => undefined);
    });
    const { container } = renderPage();
    await ask();
    const word = () => container.querySelector(".thinking")?.textContent;
    act(() => {
      vi.advanceTimersByTime(WORD_MS * 3);
    });
    expect(word()).toBe(`${THINKING_WORDS.research[3]}…`);
    act(() => handlers!.onStep(step("gaps")));
    expect(word()).toBe(`${THINKING_WORDS.gaps[0]}…`);
  } finally {
    vi.useRealTimers();
  }
});

test("wordsFor gives the start words for no step and for an unknown step", () => {
  expect(wordsFor(null)).toBe(THINKING_WORDS.start);
  expect(wordsFor("mystery")).toBe(THINKING_WORDS.start);
  expect(wordsFor("constructor")).toBe(THINKING_WORDS.start);
  expect(wordsFor("verify")).toBe(THINKING_WORDS.verify);
});

test("answer shows citation numbers that open source title and url", async () => {
  streamWith([step("finalize")], (h) => h.onResult(answer()));
  renderPage();
  await ask();
  const abstract = screen.getByRole("heading", { name: "Answer" }).parentElement as HTMLElement;
  const cites = within(abstract).getAllByRole("button", { name: /^Source \d$/ });
  // Numbers follow the order of the first use: p1 is 1, p2 is 2.
  expect(cites.map((c) => c.textContent)).toEqual(["1", "2", "1"]);

  fireEvent.click(cites[1]);
  expect(cites[1]).toHaveAttribute("aria-expanded", "true");
  const pop = screen.getByRole("note");
  expect(pop).toHaveTextContent("Seine river");
  const link = within(pop).getByRole("link", { name: "https://example.org/seine" });
  expect(link).toHaveAttribute("target", "_blank");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
  expect(cites[1]).toHaveClass("mark");

  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByRole("note")).not.toBeInTheDocument();
  expect(cites[1]).toHaveAttribute("aria-expanded", "false");

  // Hover opens the popover. A click then keeps it open after the mouse leaves.
  fireEvent.mouseEnter(cites[0].parentElement as HTMLElement);
  expect(screen.getByRole("note")).toHaveTextContent("Paris - Wikipedia");
  fireEvent.click(cites[0]);
  fireEvent.mouseLeave(cites[0].parentElement as HTMLElement);
  expect(screen.getByRole("note")).toHaveTextContent("Paris - Wikipedia");
  fireEvent.click(cites[0]);
  expect(screen.queryByRole("note")).not.toBeInTheDocument();

  const notes = screen.getByRole("heading", { name: "Sources" }).parentElement as HTMLElement;
  const items = within(notes).getAllByRole("listitem");
  expect(items[0]).toHaveTextContent("Paris - Wikipedia");
  expect(items[0]).toHaveTextContent("en.wikipedia.org");
});

test("claim table shows label words and expands passage text", async () => {
  streamWith([step("finalize")], (h) =>
    h.onResult(
      answer({
        claims: [
          { text: "Paris is the capital of France.", label: "supported", sources: ["p1"] },
          { text: "It is on the Seine.", label: "not_supported", sources: ["p2"] },
          { text: "It is in Spain.", label: "contradicted", sources: ["p1"] },
          { text: "It is old.", label: null, sources: [] },
        ],
      }),
    ),
  );
  renderPage();
  await ask();
  const table = screen.getByRole("table");
  for (const word of ["Supported", "Not supported", "Contradicted", "Not checked"]) {
    expect(within(table).getByText(word)).toBeInTheDocument();
  }
  const show = within(table).getAllByRole("button", { name: "Show passage" });
  expect(show).toHaveLength(3);
  // aria-controls names the row only while the row is open.
  expect(show[1]).not.toHaveAttribute("aria-controls");
  expect(within(table).queryByText(/The Seine flows through Paris/)).not.toBeInTheDocument();
  fireEvent.click(show[1]);
  const passage = within(table).getByText(/The Seine flows through Paris/);
  // The passage keeps its line break and shows as plain text.
  expect(passage.textContent).toBe("The Seine flows through Paris.\nIt is 777 km long.");
  expect(passage).toHaveClass("passage__text");
  expect(within(table).getByText("Seine river")).toBeInTheDocument();
  const hide = within(table).getByRole("button", { name: "Hide passage" });
  expect(hide).toHaveAttribute("aria-expanded", "true");
  expect(document.getElementById(hide.getAttribute("aria-controls") as string)).not.toBeNull();
  // The table box can get the keyboard focus, so that a keyboard user can scroll it.
  expect(screen.getByRole("region", { name: "Table of claims and checks" })).toHaveAttribute("tabindex", "0");
});

test("a long passage is cut at 1,200 characters", async () => {
  const long = "word ".repeat(400); // 2,000 characters
  streamWith([step("finalize")], (h) =>
    h.onResult(
      answer({
        claims: [{ text: "Paris is the capital of France.", label: "supported", sources: ["p1"] }],
        sources: [{ id: "p1", title: "Long source", url: "https://example.org/long", text: long }],
      }),
    ),
  );
  renderPage();
  await ask();
  fireEvent.click(screen.getByRole("button", { name: "Show passage" }));
  const text = document.querySelector(".passage__text") as HTMLElement;
  expect(text.textContent?.endsWith("…")).toBe(true);
  expect(text.textContent?.length).toBeLessThanOrEqual(1201);
  expect(screen.getByText(/shows the first 1,200 characters/)).toBeInTheDocument();
});

test("abstained shows the Not enough evidence banner; time limit note when reason is 'time limit'", async () => {
  streamWith([step("finalize")], (h) =>
    h.onResult(answer({ status: "abstained", answer: "Insufficient evidence.", claims: [], sources: [] })),
  );
  const first = renderPage();
  await ask();
  expect(screen.getByText("Not enough evidence")).toBeInTheDocument();
  expect(screen.getByText("Abstained")).toBeInTheDocument();
  expect(screen.queryByText(/time limit/)).not.toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Answer" })).not.toBeInTheDocument();
  first.unmount();

  streamWith([step("finalize")], (h) =>
    h.onResult(
      answer({ status: "abstained", answer: "Insufficient evidence.", claims: [], sources: [], reason: "time limit" }),
    ),
  );
  renderPage();
  await ask();
  expect(screen.getByText("Not enough evidence")).toBeInTheDocument();
  expect(screen.getByText(/stopped at the time limit/)).toBeInTheDocument();
});

test("contradictions show both sources side by side", async () => {
  streamWith([step("finalize")], (h) =>
    h.onResult(
      answer({
        contradictions: [{ a: "p1", b: "p2", description: "The two sources give different years." }],
      }),
    ),
  );
  renderPage();
  await ask();
  const section = screen.getByRole("heading", { name: "Contradictions" }).parentElement as HTMLElement;
  expect(section).toHaveTextContent("The two sources give different years.");
  const pair = section.querySelector(".contra__pair") as HTMLElement;
  const sides = pair.querySelectorAll(".contra__side");
  expect(sides).toHaveLength(2);
  expect(sides[0]).toHaveTextContent("Source A");
  expect(sides[0]).toHaveTextContent("Paris - Wikipedia");
  expect(sides[1]).toHaveTextContent("Source B");
  expect(sides[1]).toHaveTextContent("Seine river");
  // Each side shows its passage text, so that the reader can compare them.
  expect(sides[0]).toHaveTextContent("Paris is the capital and largest city of France.");
  expect(sides[1]).toHaveTextContent("The Seine flows through Paris.");
});

test("footer shows providers used, LLM calls, and elapsed time", async () => {
  streamWith([step("plan", 0, 0, 1.2), step("finalize", 2, 5, 42.34)], (h) => h.onResult(answer()));
  renderPage();
  await ask();
  const foot = document.querySelector(".answer__foot") as HTMLElement;
  expect(foot).toHaveTextContent("Search providerswikipedia, openalex");
  expect(foot).toHaveTextContent("LLM calls7");
  expect(foot).toHaveTextContent("Time42.3 s");
});

test("error message is shown; Ask button works again", async () => {
  streamWith([step("plan")], (h) => h.onError("LLM quota used up. Try again later."));
  renderPage();
  await ask();
  expect(screen.getByRole("alert")).toHaveTextContent("LLM quota used up. Try again later.");
  expect(screen.getByRole("alert")).toHaveTextContent("Wait some minutes. Then click Ask again.");
  const button = screen.getByRole("button", { name: "Ask" });
  expect(button).toBeEnabled();

  // A handler error rejects askStream. The page shows a short message.
  askMock.mockRejectedValueOnce(new Error("boom"));
  await act(async () => {
    fireEvent.click(button);
  });
  expect(screen.getByRole("alert")).toHaveTextContent(PAGE_FAILED);
  expect(screen.getByRole("alert")).not.toHaveTextContent("boom");
  // The message already tells what to do, so there is no second note.
  expect(screen.getByRole("alert").querySelector(".banner__note")).toBeNull();

  streamWith([step("finalize")], (h) => h.onResult(answer()));
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: "Ask" }));
  });
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(screen.getByText("Answered")).toBeInTheDocument();
  expect(askMock).toHaveBeenCalledTimes(3);
});

test("read-only config disables the box and shows the notice", async () => {
  configMock.mockResolvedValue({ read_only: true, search_providers: [] });
  renderPage();
  await waitFor(() => expect(screen.getByLabelText("Your question")).toBeDisabled());
  expect(screen.getByText(/This copy of the app is read-only/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
  expect(screen.getByRole("link", { name: "Benchmarks" })).toHaveAttribute("href", "/benchmarks");
});

test("shows model html as text and blocks unsafe links", async () => {
  streamWith([step("finalize")], (h) =>
    h.onResult(
      answer({
        answer: "<script>alert(1)</script> [p1]",
        claims: [{ text: "<script>alert(1)</script>", label: "supported", sources: ["p1"] }],
        sources: [{ id: "p1", title: "<img src=x onerror=alert(1)>", url: "javascript:alert(1)" }],
      }),
    ),
  );
  const { container } = renderPage();
  await ask();
  expect(screen.getAllByText("<script>alert(1)</script>").length).toBeGreaterThanOrEqual(2);
  expect(screen.getAllByText("<img src=x onerror=alert(1)>").length).toBeGreaterThanOrEqual(1);
  expect(container.querySelector("script")).toBeNull();
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  fireEvent.click(screen.getAllByRole("button", { name: "Source 1" })[0]);
  expect(container.querySelector('a[href^="javascript"]')).toBeNull();
  expect(screen.getByRole("note")).toHaveTextContent("No link. The URL is not http or https.");
});

test("leaving the page aborts the request", async () => {
  let signal: AbortSignal | undefined;
  askMock.mockImplementation(async (_q, _d, h, s) => {
    signal = s;
    h.onStep(step("plan"));
    await new Promise(() => undefined);
  });
  const abortSpy = vi.spyOn(AbortController.prototype, "abort");
  const view = renderPage();
  await ask();
  expect(signal?.aborted).toBe(false);
  view.unmount();
  expect(abortSpy).toHaveBeenCalled();
  expect(signal?.aborted).toBe(true);
  abortSpy.mockRestore();
});

test("Stop aborts the request and Ask works again", async () => {
  let signal: AbortSignal | undefined;
  askMock.mockImplementation(async (_q, _d, _h, s) => {
    signal = s;
    await new Promise(() => undefined);
  });
  renderPage();
  await ask();
  const stop = screen.getByRole("button", { name: "Stop" });
  stop.focus();
  fireEvent.click(stop);
  expect(signal?.aborted).toBe(true);
  const button = screen.getByRole("button", { name: "Ask" });
  expect(button).toBeEnabled();
  // The Stop button goes away. The focus goes to the Ask button, not to the page body.
  expect(button).toHaveFocus();
});

test("error notes tell the user what to do for each kind of error", () => {
  expect(errorNote(CONNECTION_LOST)).toMatch(/server runs and that the network works/);
  expect(errorNote(BAD_QUESTION)).toMatch(/1 to 500 characters/);
  expect(errorNote("One question at a time. Please wait.")).toMatch(/Wait until the other question is finished/);
  expect(errorNote("Read-only mode: asking is turned off.")).toMatch(/Go to Benchmarks/);
  expect(errorNote("Internal error: ValueError")).toMatch(/read the server log/);
  expect(errorNote("The server sent HTTP 502.")).toMatch(/server runs/);
  expect(errorNote("LLM quota used up. Try again later.")).toMatch(/Wait some minutes/);
  expect(errorNote(PAGE_FAILED)).toBeNull();
  expect(errorNote("Missing required settings: AGENT_MODEL")).toBe("Read the message. Then click Ask again.");
});

test("the Ask button stays off until the config loads", async () => {
  let resolve: (v: { read_only: boolean; search_providers: string[] }) => void = () => undefined;
  configMock.mockReturnValue(new Promise((r) => (resolve = r)));
  renderPage();
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "Q?" } });
  expect(screen.getByRole("button", { name: "Ask" })).toBeDisabled();
  await act(async () => resolve({ read_only: false, search_providers: [] }));
  expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled();
});

test("the Ask button turns on when the config does not load", async () => {
  configMock.mockRejectedValue(new Error("down"));
  renderPage();
  fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "Q?" } });
  await waitFor(() => expect(screen.getByRole("button", { name: "Ask" })).toBeEnabled());
});

test("hover over another number does not close a pinned popover", async () => {
  streamWith([step("finalize")], (h) => h.onResult(answer()));
  renderPage();
  await ask();
  const cites = screen.getAllByRole("button", { name: /^Source \d$/ });
  // Pin number 1 with a click.
  fireEvent.click(cites[0]);
  expect(cites[0]).toHaveAttribute("aria-expanded", "true");
  // The mouse goes over number 2 and then away.
  fireEvent.mouseEnter(cites[1].parentElement as HTMLElement);
  expect(cites[1]).toHaveAttribute("aria-expanded", "true");
  expect(cites[0]).toHaveAttribute("aria-expanded", "true");
  fireEvent.mouseLeave(cites[1].parentElement as HTMLElement);
  expect(cites[1]).toHaveAttribute("aria-expanded", "false");
  // Number 1 is still open.
  expect(cites[0]).toHaveAttribute("aria-expanded", "true");
  expect(screen.getAllByRole("note")).toHaveLength(1);
  expect(screen.getByRole("note")).toHaveTextContent("Paris - Wikipedia");
});
