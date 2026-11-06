import SafeLink, { urlHost } from "./SafeLink";
import type { NumberedSource } from "./citations";

interface SourceRefProps {
  source: NumberedSource;
  /** Show the footnote number before the title. An ordered list shows the number itself. */
  showNumber?: boolean;
  /** Show the passage id under the title. */
  showId?: boolean;
}

/** One source as an end note: the number, the title, and the URL host as a link. */
export default function SourceRef({ source, showNumber = true, showId = false }: SourceRefProps) {
  const host = urlHost(source.url);
  return (
    <span className="source-ref">
      {showNumber && (
        <span className="source-ref__n num">
          <span className="visually-hidden">Source </span>
          {source.n}
        </span>
      )}
      <span className="source-ref__body">
        <span className="source-ref__title">{source.title || "Untitled source"}</span>{" "}
        {host ? (
          <SafeLink href={source.url} className="source-ref__host">
            {host}
            <span className="visually-hidden"> (opens in a new tab)</span>
          </SafeLink>
        ) : (
          <span className="source-ref__host">No link. The URL is not http or https.</span>
        )}
        {showId && <span className="source-ref__id">Passage id {source.id}</span>}
      </span>
    </span>
  );
}
