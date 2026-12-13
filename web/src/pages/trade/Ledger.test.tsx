import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Ledger from "./Ledger";
import Portfolio from "../overview/Portfolio";
import OriginLine from "../../components/stack/OriginLine";

const copies = { total: 2, held_own: 0, held_selling: 1, held_deck: 0, held_mystery: 0, sold: 1, given: 0, other: 0 };
const line = (o: object = {}) => ({ line: "opening", id: "o1", label: "30th Celebration Collection Box", date: "2026-11-12", units: 1, cost: 8800, currency: "EUR", copies,
  held_value: 500, unpriced: 0, received_other: {}, listed: 0, received: 6000, recovered_pct: 68.2, remaining: 2800, result: -2300, recovered: false, ...o });
const ledger = { items: [line(), line({ line: "item", id: "s1", label: "Pikachu", cost: null, recovered_pct: null, remaining: null, result: null, held_value: 0, received: 0 })],
  total_lines: 2, totals: { lines: 2, cost: 8800, cost_unknown: 1, received: 6000, held_value: 500, unpriced: 0, result: -2300, not_recovered: 1, currency_other: { USD: 1000 }, listed: 0 } };
const detail = { ...line(), held: [{ source: "collection", stack_id: "s", card_id: "pokemon:a-1", name: "Pikachu", ownership: "selling", quantity: 1, value: 500 }],
  sold: [{ exit_id: "e", card_id: "pokemon:a-2", name: "Charizard", date: "2026-11-20", quantity: 1, net: 6000, currency: "EUR", platform: "vinted" }],
  given: [{ exit_id: "g", card_id: "pokemon:a-3", name: "Gifted card", date: "2026-11-21", quantity: 1, reason: "gifted" }] };

describe("Trade > Ledger", () => {
  it("shows the KPIs, one line per investment with its recovered bar, and the unknown-cost state", async () => {
    mockApi({ "/api/trade/ledger": ledger });
    renderPage(<Ledger />);
    expect(await screen.findByText("30th Celebration Collection Box")).toBeInTheDocument();
    expect(screen.getByText("Invested")).toBeInTheDocument();
    expect(screen.getByText(/1 line without a cost left out/)).toBeInTheDocument();
    expect(screen.getAllByRole("progressbar", { name: "Recovered" })[0]).toHaveAttribute("aria-valuenow", "68");
    expect(screen.getByText("68.2%")).toBeInTheDocument();
    expect(screen.getByText("cost unknown")).toBeInTheDocument();
    expect(screen.getByText(/Not converted/)).toBeInTheDocument();
    expect(screen.getAllByText(/1 held · 1 sold/).length).toBe(2);
  });
  it("opens a line to show held, sold and given away copies", async () => {
    mockApi({ "/api/trade/ledger": ledger, "/api/trade/ledger/opening/o1": detail });
    renderPage(<Ledger />);
    await userEvent.click(await screen.findByRole("button", { name: /30th Celebration/ }));
    expect(await screen.findByText("Held now")).toBeInTheDocument();
    expect(screen.getByText("Charizard")).toBeInTheDocument();
    expect(screen.getByText(/Given away/)).toBeInTheDocument();
    expect(screen.getByText("Gifted card")).toBeInTheDocument();
  });
  it("filters send kind, status and name, and show the empty state", async () => {
    mockApi({ "/api/trade/ledger": ledger });
    renderPage(<Ledger />);
    await screen.findByText("30th Celebration Collection Box");
    const f = mockApi({ "/api/trade/ledger": { items: [], total_lines: 0, totals: { ...ledger.totals, lines: 0 } } });
    await userEvent.type(screen.getByLabelText("Search ledger"), "zzz");
    expect(await screen.findByText("No investments match")).toBeInTheDocument();
    await waitFor(() => expect(f.mock.calls.some((c) => String(c[0]).includes("q=zzz"))).toBe(true));
  });
});

describe("Overview > Portfolio", () => {
  const p = { groups: ["own", "selling", "decks", "sealed", "slabs", "others"].map((key, n) => ({ key, copies: n, value: n * 1000, cost: 0, cost_missing: n, unpriced: key === "sealed" ? 2 : 0 })),
    total: { copies: 15, value: 15000, cost: 400, cost_missing: 15, unpriced: 2 }, by_origin: { opening: 6500, bundle: 1000, item: 3000, unlinked: 4500, unpriced: { opening: 0, bundle: 0, item: 0, unlinked: 0 } } };
  it("shows the total, every group once with its link and the tracked strip", async () => {
    mockApi({ "/api/trade/portfolio": p });
    renderPage(<Portfolio />);
    expect(await screen.findByText("Value now")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sealed, 3 copies" })).toHaveAttribute("href", "/collection/sealed");
    expect(screen.getByRole("link", { name: "Deck cards, 2 copies" })).toHaveAttribute("href", "/decks/cards");
    expect(screen.getByText(/2 not priced/)).toBeInTheDocument();
    expect(screen.getByText("No record (added by hand)")).toBeInTheDocument();
  });
  it("explains an empty portfolio", async () => {
    mockApi({ "/api/trade/portfolio": { ...p, total: { copies: 0, value: 0, cost: 0, cost_missing: 0, unpriced: 0 } } });
    renderPage(<Portfolio />);
    expect(await screen.findByText("Nothing held yet")).toBeInTheDocument();
  });
});

describe("Stack origin line", () => {
  it("names the opening, links to its ledger line and warns about copies without a record", () => {
    renderPage(<OriginLine quantity={3} origins={[{ kind: "opening", id: "o1", quantity: 1, label: "Box", cost: 8800, currency: "EUR" }]} />);
    expect(screen.getByRole("link", { name: "Box" })).toHaveAttribute("href", "/trade/ledger?kind=opening&line=opening:o1");
    expect(screen.getByText(/2 other copies without a record/)).toBeInTheDocument();
  });
  it("renders nothing without origins", () => {
    const { container } = renderPage(<OriginLine quantity={3} origins={[]} />);
    expect(container.textContent).toBe("");
  });
});
