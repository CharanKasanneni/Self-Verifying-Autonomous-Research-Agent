import { expect, test } from "vitest";
import { render, screen } from "@testing-library/react";
import SafeLink, { safeUrl, urlHost } from "./SafeLink";
import StatusBadge, { DEV_SPLIT_TEXT, SplitBadge, VerdictBadge } from "./StatusBadge";
import Timeline, { formatSeconds, stepLabel } from "./Timeline";
import { numberSources, parseAnswer } from "./citations";
import { own } from "./benchmarks";
import PassageText, { capPassage } from "./PassageText";

test("SafeLink makes a link only for http and https", () => {
  render(
    <>
      <SafeLink href="https://example.org/a">good</SafeLink>
      <SafeLink href="javascript:alert(1)">bad</SafeLink>
      <SafeLink href=" data:text/html,x">data</SafeLink>
      <SafeLink href={null}>none</SafeLink>
    </>,
  );
  const good = screen.getByRole("link", { name: "good" });
  expect(good).toHaveAttribute("href", "https://example.org/a");
  expect(good).toHaveAttribute("target", "_blank");
  expect(good).toHaveAttribute("rel", "noopener noreferrer");
  expect(screen.getAllByRole("link")).toHaveLength(1);
  expect(screen.getByText("bad").tagName).toBe("SPAN");
  expect(safeUrl("HTTP://Example.org")).toBe("http://example.org/");
  expect(safeUrl("https://")).toBeNull();
  expect(urlHost("https://www.example.org/x")).toBe("example.org");
});

test("badges have a glyph and a word", () => {
  render(
    <>
      <StatusBadge status="partial" />
      <StatusBadge status={null} />
      <SplitBadge split="dev" />
      <VerdictBadge verdict="inconclusive" />
    </>,
  );
  expect(screen.getByText("Partial").previousSibling).toHaveAttribute("aria-hidden", "true");
  expect(screen.getByText("Not checked")).toBeInTheDocument();
  expect(screen.getByText(DEV_SPLIT_TEXT)).toHaveTextContent("Dev — for tuning, not final results");
  expect(screen.getByText("Inconclusive")).toBeInTheDocument();
});

test("step labels and times", () => {
  expect(stepLabel("gaps")).toBe("Checking for gaps");
  expect(stepLabel("other")).toBe("other");
  expect(formatSeconds(4.25)).toBe("4.3 s");
  expect(formatSeconds(125)).toBe("2 min 5 s");
  render(<Timeline steps={[]} running />);
  expect(screen.getByText("Starting")).toBeInTheDocument();
});

test("answer lines and footnote numbers follow the first use", () => {
  const lines = parseAnswer("A [x,y]\n\nB [z, x]\nC");
  expect(lines).toEqual([
    { text: "A", ids: ["x", "y"] },
    { text: "B", ids: ["z", "x"] },
    { text: "C", ids: [] },
  ]);
  const sources = numberSources(
    {
      status: "answered",
      answer: "",
      claims: [],
      sources: [
        { id: "q", title: "Q", url: "" },
        { id: "z", title: "Z", url: "" },
        { id: "x", title: "X", url: "" },
      ],
      contradictions: [],
      provider_used: [],
      llm_calls: 0,
    },
    lines,
  );
  // y is not a known source. q is not in the answer, so it comes last.
  expect(sources.map((s) => [s.id, s.n])).toEqual([
    ["x", 1],
    ["z", 2],
    ["q", 3],
  ]);
});

test("times round the total first and never show 60 s", () => {
  expect(formatSeconds(59.94)).toBe("59.9 s");
  expect(formatSeconds(59.96)).toBe("1 min 0 s");
  expect(formatSeconds(119.6)).toBe("2 min 0 s");
  expect(formatSeconds(119.4)).toBe("1 min 59 s");
});

test("lookups use own keys only", () => {
  expect(own({ a: 1 }, "a")).toBe(1);
  expect(own({ a: 1 }, "constructor")).toBeUndefined();
  expect(stepLabel("constructor")).toBe("constructor");
  expect(stepLabel("toString")).toBe("toString");
  render(<StatusBadge status="constructor" />);
  expect(screen.getByText("constructor")).toBeInTheDocument();
});

test("a long passage is cut and a short one is not", () => {
  expect(capPassage("abc", 5)).toEqual({ text: "abc", cut: false });
  expect(capPassage("abcdefgh", 5)).toEqual({ text: "abcde…", cut: true });
  render(<PassageText text={undefined} />);
  expect(screen.getByText("The server sent no text for this passage.")).toBeInTheDocument();
});
