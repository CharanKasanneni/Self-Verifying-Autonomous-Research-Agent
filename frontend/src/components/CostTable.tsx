import type { Scores } from "../api/types";
import TableScroll from "./TableScroll";
import { COST_COLUMNS, asCI, fmtCI, fmtN } from "./benchmarks";

/** The cost of each system, with the same columns as the "Cost" table of report.md. It uses all results of each system. */
export default function CostTable({ scores }: { scores: Scores }) {
  const systems = Object.entries(scores.systems ?? {});
  if (systems.length === 0) return <p className="quiet">This run has no cost data.</p>;
  return (
    <TableScroll label="Cost for each system">
      <table className="data-table">
        <caption className="visually-hidden">Cost for each system: mean and 95% confidence interval</caption>
        <thead>
          <tr>
            <th scope="col">System</th>
            {COST_COLUMNS.map((c) => (
              <th key={c.key} scope="col" className="is-num">
                {c.label}
              </th>
            ))}
            <th scope="col" className="is-num">
              n
            </th>
            <th scope="col" className="is-num">
              n (uncached)
            </th>
          </tr>
        </thead>
        <tbody>
          {systems.map(([name, s]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              {COST_COLUMNS.map((c) => (
                <td key={c.key} className="is-num">
                  {fmtCI(asCI(s?.[c.key]))}
                </td>
              ))}
              <td className="is-num">{fmtN(asCI(s?.llm_calls))}</td>
              <td className="is-num">{fmtN(asCI(s?.wall_s))}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableScroll>
  );
}
