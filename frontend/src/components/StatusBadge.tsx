import { own } from "./benchmarks";

// Status badges. A badge always has a glyph and a word. The color is extra (DESIGN.md section 7).

interface BadgeSpec {
  glyph: string;
  word: string;
  tone: string;
}

const STATUS: Record<string, BadgeSpec> = {
  answered: { glyph: "✓", word: "Answered", tone: "answered" },
  partial: { glyph: "◐", word: "Partial", tone: "partial" },
  abstained: { glyph: "–", word: "Abstained", tone: "abstained" },
  error: { glyph: "✕", word: "Error", tone: "error" },
  supported: { glyph: "✓", word: "Supported", tone: "supported" },
  not_supported: { glyph: "?", word: "Not supported", tone: "not_supported" },
  contradicted: { glyph: "✕", word: "Contradicted", tone: "contradicted" },
};

const UNCHECKED: BadgeSpec = { glyph: "–", word: "Not checked", tone: "unchecked" };

function Badge({ spec }: { spec: BadgeSpec }) {
  return (
    <span className={`badge badge--${spec.tone}`}>
      {spec.glyph && <span aria-hidden="true">{spec.glyph}</span>}
      <span>{spec.word}</span>
    </span>
  );
}

/**
 * The badge for an answer status (answered, partial, abstained, error) or a claim label
 * (supported, not_supported, contradicted). Null or a missing label shows "Not checked".
 * An unknown value shows its own text in the neutral color.
 */
export default function StatusBadge({ status }: { status: string | null | undefined }) {
  if (status === null || status === undefined || status === "") return <Badge spec={UNCHECKED} />;
  const spec = own(STATUS, status) ?? { glyph: "–", word: status, tone: "unchecked" };
  return <Badge spec={spec} />;
}

export const DEV_SPLIT_TEXT = "Dev — for tuning, not final results";

/** The badge for a dataset split. Dev runs are for tuning; test runs give the final results. */
export function SplitBadge({ split }: { split: string | null | undefined }) {
  if (split === "dev") return <Badge spec={{ glyph: "", word: DEV_SPLIT_TEXT, tone: "dev" }} />;
  if (split === "test") return <Badge spec={{ glyph: "", word: "Test", tone: "test" }} />;
  if (!split) return null;
  return <Badge spec={{ glyph: "", word: split, tone: "unchecked" }} />;
}

const VERDICT: Record<string, BadgeSpec> = {
  supported: { glyph: "✓", word: "Supported", tone: "supported" },
  "not supported": { glyph: "✕", word: "Not supported", tone: "contradicted" },
  "not supported (abstains on answerable questions)": {
    glyph: "✕",
    word: "Not supported (abstains on answerable questions)",
    tone: "contradicted",
  },
  inconclusive: { glyph: "~", word: "Inconclusive", tone: "not_supported" },
  "no data": { glyph: "–", word: "No data", tone: "unchecked" },
};

/** The badge for a hypothesis verdict. */
export function VerdictBadge({ verdict }: { verdict: string }) {
  return <Badge spec={own(VERDICT, verdict) ?? { glyph: "–", word: verdict, tone: "unchecked" }} />;
}
