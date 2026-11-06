import { useEffect, useId, useRef, useState } from "react";
import type { ChartRow } from "./benchmarks";
import { fmtCI } from "./benchmarks";

interface CIChartProps {
  title: string;
  rows: ChartRow[];
  domain?: [number, number];
  /** Fixed width in px. Without it, the chart takes the width of its box. */
  width?: number;
}

/** The width of a chart before the box is measured (and in tests). */
export const DEFAULT_WIDTH = 560;

/** Under this width, the system name and the value go on a line above each row. */
const NARROW = 440;

export interface ChartLayout {
  width: number;
  narrow: boolean;
  marginLeft: number;
  marginRight: number;
  plotWidth: number;
  rowHeight: number;
  /** y of the whisker in a row, from the top of the row. */
  markY: number;
  axisHeight: number;
}

export function chartLayout(width: number): ChartLayout {
  const narrow = width < NARROW;
  const marginLeft = narrow ? 8 : 112;
  const marginRight = narrow ? 8 : 136;
  return {
    width,
    narrow,
    marginLeft,
    marginRight,
    plotWidth: Math.max(40, width - marginLeft - marginRight),
    rowHeight: narrow ? 46 : 34,
    markY: narrow ? 32 : 17,
    axisHeight: 26,
  };
}

/** x = (v - d0) / (d1 - d0) * plotWidth. A value out of the domain stays at the edge. */
export function xScale(v: number, domain: [number, number], plotWidth: number): number {
  const [d0, d1] = domain;
  const t = d1 === d0 ? 0 : (v - d0) / (d1 - d0);
  return Math.min(1, Math.max(0, t)) * plotWidth;
}

function ticks([d0, d1]: [number, number]): number[] {
  return [0, 0.25, 0.5, 0.75, 1].map((t) => d0 + t * (d1 - d0));
}

function tickText(v: number): string {
  return Number.isInteger(v) ? String(v) : String(Number(v.toFixed(2)));
}

/**
 * The end of a whisker. A normal end has a cap. An end that is out of the domain has an arrow
 * at the edge of the plot, so that the reader sees that the interval goes further.
 */
function WhiskerEnd({ x, y, side, clamped }: { x: number; y: number; side: "low" | "high"; clamped: boolean }) {
  if (!clamped) return <line className="ci-chart__cap" x1={x} x2={x} y1={y - 5} y2={y + 5} />;
  const d = side === "low" ? 6 : -6;
  return (
    <path
      className="ci-chart__arrow"
      data-side={side}
      d={`M ${x + d} ${y - 5} L ${x} ${y} L ${x + d} ${y + 5}`}
    />
  );
}

/** Measure the width of a box. Without ResizeObserver (tests), keep the default. */
function useWidth(fixed: number | undefined) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(fixed ?? DEFAULT_WIDTH);
  useEffect(() => {
    if (fixed !== undefined || typeof ResizeObserver === "undefined" || !ref.current) return;
    const el = ref.current;
    const ro = new ResizeObserver(() => {
      const w = Math.round(el.clientWidth);
      if (w > 0) setWidth(w);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [fixed]);
  return [ref, fixed ?? width] as const;
}

/**
 * A dot-and-whisker chart: one row for each system. The dot is the mean.
 * The line is the 95% confidence interval. The agent row has the accent color.
 */
export default function CIChart({ title, rows, domain = [0, 1], width: fixedWidth }: CIChartProps) {
  const [boxRef, width] = useWidth(fixedWidth);
  const titleId = useId();
  const L = chartLayout(width);
  const plotTop = 4;
  const height = plotTop + rows.length * L.rowHeight + L.axisHeight;
  const x = (v: number) => L.marginLeft + xScale(v, domain, L.plotWidth);
  const ns = Array.from(new Set(rows.map((r) => r.n)));

  return (
    <figure className="ci-chart" aria-labelledby={titleId}>
      <figcaption>
        <h3 id={titleId} className="ci-chart__title">
          {title}
        </h3>
      </figcaption>
      <div ref={boxRef} className="ci-chart__box">
        <svg
          className="ci-chart__svg"
          width={L.width}
          height={height}
          viewBox={`0 0 ${L.width} ${height}`}
          aria-hidden="true"
          focusable="false"
        >
          {ticks(domain).map((t) => (
            <g key={t} className="ci-chart__tick">
              <line x1={x(t)} x2={x(t)} y1={plotTop} y2={plotTop + rows.length * L.rowHeight} />
              <text x={x(t)} y={height - 8} textAnchor="middle">
                {tickText(t)}
              </text>
            </g>
          ))}
          {rows.map((r, i) => {
            const top = plotTop + i * L.rowHeight;
            const y = top + L.markY;
            const tone = r.system === "agent" ? "ci-chart__row ci-chart__row--agent" : "ci-chart__row";
            return (
              <g key={r.system} className={tone} data-system={r.system}>
                {L.narrow ? (
                  <>
                    <text className="ci-chart__label" x={L.marginLeft} y={top + 14}>
                      {r.system}
                    </text>
                    <text className="ci-chart__value" x={L.width - L.marginRight} y={top + 14} textAnchor="end">
                      {fmtCI(r)}
                    </text>
                  </>
                ) : (
                  <>
                    <text className="ci-chart__label" x={L.marginLeft - 14} y={y + 4} textAnchor="end">
                      {r.system}
                    </text>
                    <text className="ci-chart__value" x={L.width} y={y + 4} textAnchor="end">
                      {fmtCI(r)}
                    </text>
                  </>
                )}
                <line className="ci-chart__whisker" x1={x(r.low)} x2={x(r.high)} y1={y} y2={y} />
                <WhiskerEnd x={x(r.low)} y={y} side="low" clamped={r.low < domain[0]} />
                <WhiskerEnd x={x(r.high)} y={y} side="high" clamped={r.high > domain[1]} />
                <circle className="ci-chart__dot" cx={x(r.mean)} cy={y} r={5} />
              </g>
            );
          })}
        </svg>
      </div>
      {/* A table ignores overflow: hidden, so the hidden box is a div around it. */}
      <div className="visually-hidden">
        <table>
          <caption>{title}: mean and 95% confidence interval for each system</caption>
          <thead>
            <tr>
              <th scope="col">System</th>
              <th scope="col">Mean</th>
              <th scope="col">Low</th>
              <th scope="col">High</th>
              <th scope="col">n</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.system}>
                <th scope="row">{r.system}</th>
                <td>{r.mean.toFixed(3)}</td>
                <td>{r.low.toFixed(2)}</td>
                <td>{r.high.toFixed(2)}</td>
                <td>{r.n}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="ci-chart__n num">
        {ns.length === 1
          ? `n = ${ns[0]} questions`
          : `n: ${rows.map((r) => `${r.system} ${r.n}`).join(", ")}`}
      </p>
    </figure>
  );
}
