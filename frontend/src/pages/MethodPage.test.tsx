import { expect, test } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import MethodPage from "./MethodPage";

function renderPage() {
  return render(
    <MemoryRouter>
      <MethodPage />
    </MemoryRouter>,
  );
}

test("the page has the five section headings", () => {
  renderPage();
  expect(screen.getByRole("heading", { level: 1, name: "Method" })).toBeInTheDocument();
  for (const name of ["How the agent works", "Baselines", "Datasets", "Metrics", "Limits"]) {
    expect(screen.getByRole("heading", { level: 2, name })).toBeInTheDocument();
  }
});

test("the step diagram is an inline SVG with the six step labels", () => {
  renderPage();
  const svg = screen.getByRole("img", { name: /Planning.*Done/ });
  expect(svg.tagName.toLowerCase()).toBe("svg");
  for (const label of [
    "Planning",
    "Searching sources",
    "Checking for gaps",
    "Writing claims",
    "Reviewer checking claims",
    "Done",
  ]) {
    expect(within(svg as unknown as HTMLElement).getByText(label)).toBeInTheDocument();
  }
});

test("only the page head stands outside a sheet", () => {
  const { container } = renderPage();
  const page = container.querySelector(".page") as HTMLElement;
  const outside = Array.from(page.children).filter(
    (el) => !el.classList.contains("page-head") && !el.classList.contains("sheet"),
  );
  expect(outside).toHaveLength(0);
});

test("the limits section says the judge can be wrong", () => {
  renderPage();
  expect(screen.getByText(/judge is a model/i)).toBeInTheDocument();
});

test("the diagram shows both loops back to Searching sources and marks the verify step", () => {
  const { container } = renderPage();
  const svg = screen.getByRole("img", { name: /Planning.*Done/ });
  const label = svg.getAttribute("aria-label") ?? "";
  expect(label).toMatch(/After Checking for gaps.*Searching sources/);
  expect(label).toMatch(/After Reviewer checking claims.*Searching sources/);
  expect(container.querySelectorAll(".method-flow__loop")).toHaveLength(2);
  const verify = container.querySelector(".method-flow__node--verify");
  expect(verify?.nextElementSibling?.textContent).toBe("Reviewer checking claims");
});

test("the plan and gap steps use the depth settings of the backend", () => {
  renderPage();
  expect(screen.getByText(/Quick mode writes 2\. Standard mode writes 3\. Deep mode writes 4\./)).toBeInTheDocument();
  expect(screen.getByText(/Quick mode does not do this\. Standard mode and Deep mode can do it 2 extra times\./)).toBeInTheDocument();
  expect(screen.queryByText(/3 to 5/)).toBeNull();
});
