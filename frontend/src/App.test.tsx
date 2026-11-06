import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "./App";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  // No network in tests: every fetch gets a fixed config.
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response(JSON.stringify({ read_only: false, search_providers: [] }), { status: 200 })),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

test("App shows the three nav links and the Ask page at /", () => {
  renderAt("/");
  const nav = screen.getByRole("navigation", { name: "Pages" });
  const links = within(nav).getAllByRole("link");
  expect(links.map((l) => l.textContent)).toEqual(["Ask", "Benchmarks", "Method"]);
  expect(within(nav).getByRole("link", { name: "Ask" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("heading", { level: 1, name: "Ask a question" })).toBeInTheDocument();
});

test("routes show the Benchmarks, run, and Method pages", () => {
  renderAt("/benchmarks");
  expect(screen.getByRole("heading", { level: 1, name: "Benchmarks" })).toBeInTheDocument();
});

test("route /benchmarks/:id shows the run page", () => {
  renderAt("/benchmarks/run_1");
  expect(screen.getByRole("heading", { level: 1, name: "Run run_1" })).toBeInTheDocument();
});

test("route /method shows the Method page", () => {
  renderAt("/method");
  expect(screen.getByRole("heading", { level: 1, name: "Method" })).toBeInTheDocument();
});

test("GitHub link only when VITE_REPO_URL is set", () => {
  vi.stubEnv("VITE_REPO_URL", "");
  const first = renderAt("/");
  expect(screen.queryByRole("link", { name: /GitHub/ })).not.toBeInTheDocument();
  first.unmount();

  vi.stubEnv("VITE_REPO_URL", "https://github.com/example/research-agent");
  renderAt("/");
  const link = screen.getByRole("link", { name: /GitHub/ });
  expect(link).toHaveAttribute("href", "https://github.com/example/research-agent");
  expect(link).toHaveAttribute("rel", "noopener noreferrer");
});

test("GitHub link is not shown for a URL that is not http or https", () => {
  vi.stubEnv("VITE_REPO_URL", "javascript:alert(1)");
  renderAt("/");
  expect(screen.queryByRole("link", { name: /GitHub/ })).not.toBeInTheDocument();
});
