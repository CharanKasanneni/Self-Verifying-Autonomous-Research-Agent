import { Fragment, useState } from "react";
import type { Claim } from "../api/types";
import PassageText from "./PassageText";
import StatusBadge from "./StatusBadge";
import SourceRef from "./SourceRef";
import TableScroll from "./TableScroll";
import type { NumberedSource } from "./citations";

interface ClaimTableProps {
  claims: Claim[];
  sources: NumberedSource[];
}

/**
 * The claims that the agent wrote, with the label from the check and the cited sources.
 * "Show passage" opens a row with each cited passage: the source title, the link, and the passage text.
 */
export default function ClaimTable({ claims, sources }: ClaimTableProps) {
  const [open, setOpen] = useState<Set<number>>(() => new Set());
  const byId = new Map(sources.map((s) => [s.id, s]));

  if (claims.length === 0) return <p className="quiet">The agent wrote no claims.</p>;

  const toggle = (i: number) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(i)) next.delete(i);
      else next.add(i);
      return next;
    });

  return (
    <TableScroll label="Table of claims and checks">
      <table className="data-table claim-table">
        <caption className="visually-hidden">Claims and the result of the check for each claim</caption>
        <thead>
          <tr>
            <th scope="col" className="claim-table__n">
              <span className="visually-hidden">Number</span>
            </th>
            <th scope="col">Claim</th>
            <th scope="col">Check</th>
            <th scope="col">Sources</th>
          </tr>
        </thead>
        <tbody>
          {claims.map((c, i) => {
            const refs = c.sources.map((id) => byId.get(id));
            const isOpen = open.has(i);
            const rowId = `claim-src-${i}`;
            return (
              <Fragment key={i}>
                <tr className={isOpen ? "is-open" : undefined}>
                  <td className="claim-table__n num">{i + 1}</td>
                  <td className="claim-table__text">{c.text}</td>
                  <td className="claim-table__label">
                    <StatusBadge status={c.label} />
                  </td>
                  <td className="claim-table__src">
                    {c.sources.length === 0 ? (
                      <span className="quiet">None</span>
                    ) : (
                      <>
                        <span className="num claim-table__nums">
                          {refs.map((s, j) => (s ? s.n : c.sources[j])).join(", ")}
                        </span>
                        <button
                          type="button"
                          className="link-button"
                          aria-expanded={isOpen}
                          aria-controls={isOpen ? rowId : undefined}
                          onClick={() => toggle(i)}
                        >
                          {isOpen ? "Hide passage" : "Show passage"}
                        </button>
                      </>
                    )}
                  </td>
                </tr>
                {isOpen && (
                  <tr className="claim-table__detail" id={rowId}>
                    <td />
                    <td colSpan={3}>
                      <ul className="claim-table__sources">
                        {c.sources.map((id, j) => {
                          const s = refs[j];
                          return (
                            <li key={`${id}-${j}`}>
                              {s ? (
                                <>
                                  <SourceRef source={s} />
                                  <PassageText text={s.text} />
                                </>
                              ) : (
                                <span className="quiet">Passage id {id}. The answer has no details for it.</span>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </TableScroll>
  );
}
