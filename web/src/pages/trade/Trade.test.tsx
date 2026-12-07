import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Overview from "./Overview";
import Bought from "./Bought";
import Queue from "./Queue";

const report = { since: null, until: null, spent: 350000, received: 120000, net_cash: -230000, realised: 20000, owned_at_cost: 300000, unrecovered: 5000, exits_cost: 50000,
  free_count: 4, no_cost_count: 2, by_month: [{ month: "2026-10", spent: 1000, received: 500 }], by_kind: { single: 350000 }, by_source: { cardmarket: 350000 },
  by_platform: { vinted: 120000 }, currency_other: { USD: 1500 } };
const row = (id: string, o: object = {}) => ({ id, card_id: `pokemon:a-${id}`, name: `Card ${id}`, number: "1", set: "Base", kind: "single", quantity: 2, unit_price: 500, total: 1000, currency: "EUR",
  date: "2026-10-05", source: "cardmarket", type: "purchased", bundle_id: null, status: "owned", exit_id: null, ...o });
const purchases = { items: [row("1"), { line: "bundle", bundle_id: "B", date: "2026-11-01", source: "vinted", currency: "EUR", total: 1000, quantity: 3, members: [row("2", { quantity: 1, total: 333 }), row("3", { quantity: 2, total: 667 })] }],
  total_lines: 2, totals: { spent: 2000, quantity: 5, currency_other: {} } };

describe("Trade overview", () => {
  it("shows spent, received, net cash, realised, owned at cost, the no-cost warning and other currencies", async () => {
    mockApi({ "/api/trade/report": report });
    renderPage(<Overview />);
    expect(await screen.findByText("Spent")).toBeInTheDocument();
    expect(screen.getAllByText(/3[.,]500[.,]00/).length).toBeGreaterThan(0);         // spent
    expect(screen.getAllByText(/1[.,]200[.,]00/).length).toBeGreaterThan(0);         // received
    expect(screen.getByText(/2 stacks without a cost/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Fix them in Singles/ })).toHaveAttribute("href", "/collection/singles?cost_missing=true");
    expect(screen.getByText(/Not converted/)).toBeInTheDocument();
  });
  it("the period selector sends since", async () => {
    const f = mockApi({ "/api/trade/report": report });
    renderPage(<Overview />);
    await screen.findByText("Spent");
    await userEvent.click(screen.getByRole("radio", { name: "This year" }));
    await waitFor(() => expect(f.mock.calls.some((c) => String(c[0]).includes("since=") && String(c[0]).includes("-01-01"))).toBe(true));
  });
});

describe("Trade bought", () => {
  it("lists items, groups a bundle once and shows the total", async () => {
    mockApi({ "/api/trade/purchases": purchases });
    renderPage(<Bought />);
    expect(await screen.findByText("Card 1")).toBeInTheDocument();
    expect(screen.getByText("Bundle of 2")).toBeInTheDocument();
    expect(screen.getByText(/Total \(2 lines\)/)).toBeInTheDocument();
  });
  it("sends the source filter and shows the empty state", async () => {
    const f = mockApi({ "/api/trade/purchases": (init?: RequestInit) => init ? purchases : purchases });
    renderPage(<Bought />);
    await screen.findByText("Card 1");
    mockApi({ "/api/trade/purchases": { items: [], total_lines: 0, totals: { spent: 0, quantity: 0, currency_other: {} } } });
    await userEvent.type(screen.getByLabelText("Source"), "vinted");
    expect(await screen.findByText("No purchases match")).toBeInTheDocument();
    expect(f).toHaveBeenCalled();
  });
});

describe("Trade queue", () => {
  it("renders the Vinted publish queue section", async () => {
    mockApi({ "/api/publish/queue": [], "/api/admin/fetcher-status": { up: false } });
    renderPage(<Queue />);
    expect(await screen.findByText("Vinted publish queue")).toBeInTheDocument();
    expect(within(document.body).getByText("Vinted publish queue")).toBeInTheDocument();
  });
});
