import { NavLink } from "react-router-dom";
import "./TopBar.css";

const PAGES = [
  { to: "/", label: "Ask", end: true },
  { to: "/benchmarks", label: "Benchmarks", end: false },
  { to: "/method", label: "Method", end: false },
] as const;

/** Give the repository URL only when it is an http or https URL. */
export function repoUrl(): string | null {
  // Read the value at render time, so that a test can change it.
  const value = import.meta.env.VITE_REPO_URL;
  if (typeof value !== "string") return null;
  const url = value.trim();
  return /^https?:\/\//i.test(url) ? url : null;
}

function Logo() {
  // Three glass reeds over a pink core: the field of the page in small.
  return (
    <svg className="topbar__logo" viewBox="0 0 24 24" width="26" height="26" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="11" fill="var(--glass-light)" stroke="currentColor" strokeWidth="1.2" />
      <circle cx="12" cy="12" r="4.2" fill="var(--pink)" />
      <path d="M8 5.5v13M12 4v16M16 5.5v13" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}

function GitHubIcon() {
  return (
    <svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true" focusable="false">
      <path
        fill="currentColor"
        d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"
      />
    </svg>
  );
}

export default function TopBar() {
  const repo = repoUrl();
  return (
    <header className="topbar">
      <div className="topbar__inner">
        <NavLink to="/" end className="topbar__name" aria-label="Research agent, home">
          <Logo />
          <span className="topbar__title">Research agent</span>
        </NavLink>
        <nav className="topbar__nav" aria-label="Pages">
          {PAGES.map((p) => (
            <NavLink key={p.to} to={p.to} end={p.end} className="topbar__link">
              {p.label}
            </NavLink>
          ))}
        </nav>
        <div className="topbar__end">
          {repo && (
            <a className="topbar__repo" href={repo} target="_blank" rel="noopener noreferrer">
              <GitHubIcon />
              <span className="topbar__repo-text">GitHub</span>
            </a>
          )}
        </div>
      </div>
    </header>
  );
}
