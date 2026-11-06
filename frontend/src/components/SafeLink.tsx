import type { ReactNode } from "react";

/** Give the URL only when it is a valid http or https URL. Else give null. */
export function safeUrl(href: string | null | undefined): string | null {
  if (typeof href !== "string") return null;
  const value = href.trim();
  if (!/^https?:\/\//i.test(value)) return null;
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : null;
  } catch {
    return null;
  }
}

/** The host name of a safe URL, without "www.". Null for a URL that is not safe. */
export function urlHost(href: string | null | undefined): string | null {
  const url = safeUrl(href);
  if (!url) return null;
  return new URL(url).hostname.replace(/^www\./, "");
}

interface SafeLinkProps {
  href: string | null | undefined;
  children: ReactNode;
  className?: string;
}

/**
 * A link that opens only http and https URLs, in a new tab.
 * For a different URL (for example "javascript:"), it shows the children as plain text.
 */
export default function SafeLink({ href, children, className }: SafeLinkProps) {
  const url = safeUrl(href);
  if (!url) return <span className={className}>{children}</span>;
  return (
    <a className={className} href={url} target="_blank" rel="noopener noreferrer">
      {children}
    </a>
  );
}
