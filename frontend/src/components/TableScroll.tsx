import type { ReactNode } from "react";

/**
 * A box that scrolls a wide table inside it, not the page.
 * It can get the keyboard focus, so that a keyboard user can scroll it with the arrow keys.
 */
export default function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label={label}>
      {children}
    </div>
  );
}
