import { VerdictBadge } from "./StatusBadge";
import TableScroll from "./TableScroll";
import { checkHypotheses, fmtCI, fmtN } from "./benchmarks";

/**
 * The hypothesis table. The rows and the verdicts come from the backend (`run.hypotheses`),
 * which makes the same rows as the table in report.md.
 */
export default function HypothesisTable({ hypotheses }: { hypotheses: unknown }) {
  const rows = checkHypotheses(hypotheses);
  if (!rows || rows.length === 0) {
    return (
      <p className="quiet">
        The server sent no hypothesis rows for this run. Update the server, or score the run again. The report.md file
        of the run has the table.
      </p>
    );
  }
  return (
    <TableScroll label="Hypotheses and verdicts">
      <table className="data-table hyp-table">
        <caption className="visually-hidden">Hypotheses and verdicts</caption>
        <thead>
          <tr>
            <th scope="col">H</th>
            <th scope="col">Metric</th>
            <th scope="col">Difference</th>
            <th scope="col">Better</th>
            <th scope="col" className="is-num">
              Mean [95% CI]
            </th>
            <th scope="col" className="is-num">
              n
            </th>
            <th scope="col" className="is-num">
              Wrong-abstain diff
            </th>
            <th scope="col">Verdict</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.id}-${r.comparison}-${i}`}>
              <th scope="row">{r.id}</th>
              <td>{r.metric}</td>
              <td className="hyp-table__diff">{r.comparison}</td>
              <td>{r.better}</td>
              <td className="is-num">{fmtCI(r.diff)}</td>
              <td className="is-num">{fmtN(r.diff)}</td>
              <td className="is-num">{r.uses_guard ? fmtCI(r.guard) : "-"}</td>
              <td>
                <VerdictBadge verdict={r.verdict} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableScroll>
  );
}
