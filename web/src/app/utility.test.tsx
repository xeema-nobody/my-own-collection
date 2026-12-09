import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import AddMenu, { ADD_ITEMS } from "./AddMenu";
import JobsPill from "./JobsPill";

describe("AddMenu", () => {
  it("lists every way to add something, each linking to where it lives", async () => {
    renderPage(<AddMenu />);
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    for (const i of ADD_ITEMS) expect(await screen.findByRole("link", { name: new RegExp(i.label) })).toHaveAttribute("href", i.to);
  });
  it("Buy a bundle opens the bundle dialog on Singles (?add=bundle)", async () => {
    renderPage(<AddMenu />);
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByRole("link", { name: /Buy a bundle/ })).toHaveAttribute("href", "/collection/singles?add=bundle");
    expect(ADD_ITEMS.map((i) => i.label as string)).not.toContain("Bundle purchase");
  });
});

describe("JobsPill", () => {
  it("shows a running job and opens the Jobs tab", async () => {
    mockApi({ "/api/admin/jobs": [{ id: "1", type: "price_fetch", status: "running" }, { id: "2", type: "snapshot", status: "ok" }] });
    renderPage(<JobsPill />);
    const link = await screen.findByRole("link", { name: /1 job running: Price fetch/ });
    expect(link).toHaveAttribute("href", "/settings?tab=jobs");
  });
  it("is hidden when nothing runs", async () => {
    mockApi({ "/api/admin/jobs": [{ id: "2", type: "snapshot", status: "ok" }] });
    const { container } = renderPage(<JobsPill />);
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });
});
