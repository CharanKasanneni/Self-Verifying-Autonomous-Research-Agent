import { useEffect, useId, useLayoutEffect, useRef } from "react";
import SafeLink, { urlHost } from "./SafeLink";
import type { NumberedSource } from "./citations";

/** The popover starts 8 px left of the number (`.cite-pop` in base.css). */
const DEFAULT_LEFT = -8;
/** The space to keep between the popover and the window edge. */
const EDGE = 16;

export type CiteAction = "enter" | "leave" | "click" | "close";

interface CitationProps {
  source: NumberedSource;
  open: boolean;
  /** "enter" and "leave" come from the mouse. "click" toggles a pinned popover. "close" closes it. */
  onAction(action: CiteAction): void;
}

/**
 * A footnote number after a claim. Hover or click opens a popover with the source title and URL.
 * Escape closes it. The open number has the pink mark.
 */
export default function Citation({ source, open, onAction }: CitationProps) {
  const popId = useId();
  const wrapRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const popRef = useRef<HTMLSpanElement>(null);
  const host = urlHost(source.url);

  // Close on Escape and on a click outside.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onAction("close");
        buttonRef.current?.focus();
      }
    };
    const onDown = (e: PointerEvent | MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) onAction("close");
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [open, onAction]);

  // Keep the popover inside the window. Under 560 px the CSS anchors it to the paragraph.
  // Use offsetWidth and `left`: the open animation sets `transform`, which changes the measured box.
  useLayoutEffect(() => {
    const pop = popRef.current;
    const wrap = wrapRef.current;
    if (!open || !pop || !wrap) return;
    pop.style.left = "";
    const viewport = document.documentElement.clientWidth;
    if (viewport < 560 || pop.offsetWidth === 0) return;
    const start = wrap.getBoundingClientRect().left + DEFAULT_LEFT;
    const overflow = start + pop.offsetWidth - (viewport - EDGE);
    if (overflow > 0) pop.style.left = `${Math.round(DEFAULT_LEFT - Math.min(overflow, start - EDGE))}px`;
  }, [open]);

  return (
    <span
      className="cite-wrap"
      ref={wrapRef}
      onMouseEnter={() => onAction("enter")}
      onMouseLeave={() => onAction("leave")}
    >
      <button
        ref={buttonRef}
        type="button"
        className={open ? "cite mark" : "cite"}
        aria-expanded={open}
        aria-controls={open ? popId : undefined}
        aria-label={`Source ${source.n}`}
        onClick={() => onAction("click")}
      >
        {source.n}
      </button>
      {open && (
        <span className="popover cite-pop" id={popId} role="note" ref={popRef}>
          <span className="cite-pop__title">{source.title || "Untitled source"}</span>
          {host ? (
            <SafeLink href={source.url} className="cite-pop__url">
              {source.url}
            </SafeLink>
          ) : (
            <span className="cite-pop__url quiet">No link. The URL is not http or https.</span>
          )}
        </span>
      )}
    </span>
  );
}
