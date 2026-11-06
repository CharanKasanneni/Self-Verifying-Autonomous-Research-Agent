/** The maximum number of characters of a passage that the page shows. */
export const PASSAGE_LIMIT = 1200;

/** Cut a long passage at the limit and add "…". */
export function capPassage(text: string, limit = PASSAGE_LIMIT): { text: string; cut: boolean } {
  if (text.length <= limit) return { text, cut: false };
  return { text: `${text.slice(0, limit).trimEnd()}…`, cut: true };
}

/** The text of a passage, as plain text with its line breaks. A long passage is cut. */
export default function PassageText({ text }: { text: string | undefined }) {
  if (typeof text !== "string" || !text.trim()) {
    return <p className="passage passage--none">The server sent no text for this passage.</p>;
  }
  const shown = capPassage(text.trim());
  return (
    <blockquote className="passage">
      <p className="passage__text">{shown.text}</p>
      {shown.cut && (
        <p className="passage__note">
          The page shows the first {PASSAGE_LIMIT.toLocaleString("en-US")} characters. Open the source for the full
          text.
        </p>
      )}
    </blockquote>
  );
}
