import { expect, test } from "vitest";
import { render, screen } from "@testing-library/react";
import CIChart, { DEFAULT_WIDTH, chartLayout, xScale } from "./CIChart";

test("whisker and dot positions follow the values", () => {
  const { container } = render(
    <CIChart title="Exact match" rows={[{ system: "agent", mean: 0.6, low: 0.3, high: 0.9, n: 10 }]} />,
  );
  const L = chartLayout(DEFAULT_WIDTH);
  const W = L.plotWidth;
  const left = L.marginLeft;
  const row = container.querySelector('[data-system="agent"]') as SVGGElement;
  const dot = row.querySelector("circle") as SVGCircleElement;
  const whisker = row.querySelector(".ci-chart__whisker") as SVGLineElement;
  expect(Number(dot.getAttribute("cx"))).toBeCloseTo(left + 0.6 * W);
  expect(Number(whisker.getAttribute("x1"))).toBeCloseTo(left + 0.3 * W);
  expect(Number(whisker.getAttribute("x2"))).toBeCloseTo(left + 0.9 * W);
  expect(screen.getByRole("heading", { name: "Exact match" })).toBeInTheDocument();
  // The values are also in a table for a screen reader.
  expect(screen.getByRole("table")).toHaveTextContent("agent0.6000.300.9010");
});

test("x scale uses the domain and stays in it", () => {
  expect(xScale(0.5, [0, 1], 200)).toBe(100);
  expect(xScale(0, [-1, 1], 200)).toBe(100);
  expect(xScale(2, [0, 1], 200)).toBe(200);
  expect(xScale(-1, [0, 1], 200)).toBe(0);
});

test("a narrow chart puts the label above each row", () => {
  const { container } = render(
    <CIChart title="F1" width={320} rows={[{ system: "agent", mean: 0.5, low: 0.25, high: 0.75, n: 4 }]} />,
  );
  const L = chartLayout(320);
  expect(L.narrow).toBe(true);
  const dot = container.querySelector("circle") as SVGCircleElement;
  expect(Number(dot.getAttribute("cx"))).toBeCloseTo(L.marginLeft + 0.5 * L.plotWidth);
});

test("an interval out of the domain ends with an arrow, not a cap", () => {
  const { container } = render(
    <CIChart
      title="Difference"
      rows={[
        { system: "agent", mean: 0.2, low: -0.5, high: 0.4, n: 10 },
        { system: "other", mean: 0.5, low: 0.3, high: 1.4, n: 10 },
      ]}
    />,
  );
  const agent = container.querySelector('[data-system="agent"]') as SVGGElement;
  const other = container.querySelector('[data-system="other"]') as SVGGElement;
  // agent: the low end is out of [0, 1]. The high end is in it.
  expect(agent.querySelector('.ci-chart__arrow[data-side="low"]')).not.toBeNull();
  expect(agent.querySelectorAll(".ci-chart__cap")).toHaveLength(1);
  // other: the high end is out of [0, 1].
  expect(other.querySelector('.ci-chart__arrow[data-side="high"]')).not.toBeNull();
  expect(other.querySelectorAll(".ci-chart__cap")).toHaveLength(1);
  // The value text still shows the true numbers.
  expect(agent).toHaveTextContent("0.200 [-0.50, 0.40]");
});
