import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import BundleBuy from "./BundleBuy";

afterEach(() => vi.restoreAllMocks());

const CARDS = [
  { id: "pokemon:a-1", name: "Alpha", number: "1", set: { name: "Set A" }, variants: ["normal", "holofoil"], images: {} },
  { id: "pokemon:a-2", name: "Beta", number: "2", set: { name: "Set A" }, variants: ["normal"], images: {} },
  { id: "pokemon:a-3", name: "Gamma", number: "3", set: { name: "Set A" }, variants: ["normal"], images: {} },
];
const MARKET: Record<string, number | null> = { "pokemon:a-1": 1000, "pokemon:a-2": 500, "pokemon:a-3": 500 };

/** What the server would answer (integer maths like the backend for these round numbers). */
function preview(init?: RequestInit) {
  const b = JSON.parse(String(init?.body));
  const items = (b.new_items as any[]).map((n) => {
    const market = MARKET[n.card_id] ?? null;
    const weight = n.weight ?? market;
    return { id: n.key, key: n.key, new: true, name: CARDS.find((c) => c.id === n.card_id)!.name, card_id: n.card_id, quantity: n.quantity, market, weight,
      weight_source: n.weight != null ? "manual" : market != null ? "value" : "missing", joins: null, errors: market == null && n.weight == null ? [{ code: 422, msg: "no reference price" }] : [] };
  });
  if (items.some((i) => i.weight == null)) return { kind: "purchase", items, total: null, currency: "EUR", date: "2026-12-09", reference_total: null, adjustment: null, adjustment_pct: null, errors: [{ id: "x", name: "x", code: 422, msg: "no reference price" }], ok: false };
  const ref = items.reduce((s, i) => s + i.weight * i.quantity, 0);
  const total = b.total ?? Math.round(ref * b.percent / 100);
  const full = items.map((i) => { const share = Math.round(total * i.weight * i.quantity / ref); return { ...i, weight_total: i.weight * i.quantity, share, per_copy: Math.round(share / i.quantity), market_pct: Math.round(share / ((i.market as number) * i.quantity) * 1000) / 10 }; });
  return { kind: "purchase", items: full, total, currency: "EUR", date: "2026-12-09", reference_total: ref, adjustment: ref - total, adjustment_pct: Math.round((ref - total) / ref * 1000) / 10,
    percent: Math.round(total / ref * 1000) / 10, ownership: b.ownership, rounding: 0, errors: [], ok: true };
}

const routes = (extra: Record<string, unknown> = {}) => ({
  "/api/cards": { items: CARDS, total: 3, page: 1, page_size: 20 },
  "POST /api/collection/bundles/purchase/preview": preview,
  ...extra });

async function addCard(name: string) {
  await userEvent.click(screen.getByRole("button", { name: "Add a card" }));
  await userEvent.click(await screen.findByRole("button", { name: new RegExp(name) }));
}

describe("BundleBuy (22H)", () => {
  it("adds three cards, 70 % gives 14.00 and 7.00 / 3.50 / 3.50, Selling + confirm sends new_items and ownership", async () => {
    const record = { id: "b1", kind: "purchase", status: "ok", total: 1400, currency: "EUR", date: "2026-12-09", reference_total: 2000, adjustment: 600, ownership: "selling", created_at: "x",
      members: CARDS.map((c, i) => ({ stack_id: `s${i}`, card_id: c.id, name: c.name, quantity: 1, per_copy: [700, 350, 350][i], share: [700, 350, 350][i], weight: 1, weight_source: "value", created: true, merged: false, ownership: "selling" })) };
    const f = mockApi(routes({ "POST /api/collection/bundles/purchase": { status: 201, body: record } }));
    renderPage(<BundleBuy open onClose={() => {}} />);
    for (const n of ["Alpha", "Beta", "Gamma"]) await addCard(n);
    await userEvent.type(screen.getByLabelText("% of market"), "70");
    await waitFor(() => expect((screen.getByLabelText("Paid") as HTMLInputElement).value).toBe("14.00"));
    const table = screen.getByRole("table");
    await waitFor(() => expect(within(table).getAllByText(/7[.,]00/).length).toBeGreaterThan(0));
    expect(within(table).getAllByText(/3[.,]50/).length).toBeGreaterThanOrEqual(2);
    expect(within(table).getByLabelText("% of market of Alpha · Set A #1").textContent).toContain("70");
    const prev = JSON.parse(String(f.mock.calls.filter(([u]) => String(u).includes("preview")).at(-1)![1]!.body));
    expect(prev).toMatchObject({ percent: 70, ownership: "own" });
    expect(prev.total).toBeUndefined();
    expect(prev.new_items).toHaveLength(3);
    await userEvent.click(screen.getByRole("radio", { name: "Selling" }));
    const confirm = await screen.findByRole("button", { name: /Add 3 cards for/ });
    await waitFor(() => expect(confirm).toBeEnabled());
    await userEvent.click(confirm);
    await screen.findByText(/Bought 3 cards for/);
    const post = f.mock.calls.find(([u, i]) => String(u).endsWith("/bundles/purchase") && i?.method === "POST")!;
    const sent = JSON.parse(String(post[1]!.body));
    expect(sent).toMatchObject({ percent: 70, ownership: "selling" });
    expect(sent.new_items.map((n: any) => ({ card_id: n.card_id, quantity: n.quantity, condition: n.condition, language: n.language })))
      .toEqual(CARDS.map((c) => ({ card_id: c.id, quantity: 1, condition: "NM", language: "en" })));
    expect(screen.getByRole("link", { name: /Singles \(Selling\)/ })).toHaveAttribute("href", "/collection/singles?ownership=selling");
    expect(screen.getByRole("link", { name: /Trade > Bought/ })).toHaveAttribute("href", "/trade/bought");
  });

  it("typing Paid fills % of market and the default side is Own", async () => {
    const f = mockApi(routes());
    renderPage(<BundleBuy open onClose={() => {}} />);
    await addCard("Alpha"); await addCard("Beta");
    expect(screen.getByRole("radio", { name: "Own" })).toHaveAttribute("aria-checked", "true");
    await userEvent.type(screen.getByLabelText("Paid"), "10.5");
    await waitFor(() => expect((screen.getByLabelText("% of market") as HTMLInputElement).value).toBe("70"));
    const prev = JSON.parse(String(f.mock.calls.filter(([u]) => String(u).includes("preview")).at(-1)![1]!.body));
    expect(prev).toMatchObject({ total: 1050, ownership: "own" });
    expect(prev.percent).toBeUndefined();
  });

  it("a card with no price shows Fetch missing prices, which fetches that card by id", async () => {
    MARKET["pokemon:a-2"] = null;
    const f = mockApi(routes({ "POST /api/admin/prices/fetch": { started: true, cards: 1 } }));
    renderPage(<BundleBuy open onClose={() => {}} />);
    await addCard("Beta");
    await userEvent.type(screen.getByLabelText("Paid"), "5");
    const btn = await screen.findByRole("button", { name: "Fetch missing prices" });
    await userEvent.click(btn);
    await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("/prices/fetch"))).toBe(true));
    const call = f.mock.calls.find(([u]) => String(u).includes("/prices/fetch"))!;
    expect(JSON.parse(String(call[1]!.body))).toEqual({ cards: ["pokemon:a-2"] });
    MARKET["pokemon:a-2"] = 500;
  });

  it("changing the condition and copies of a row goes into the request", async () => {
    const f = mockApi(routes());
    renderPage(<BundleBuy open onClose={() => {}} />);
    await addCard("Alpha");
    await userEvent.click(screen.getByLabelText("Increase Copies of Alpha · Set A #1"));
    await userEvent.type(screen.getByLabelText("Paid"), "10");
    await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("preview"))).toBe(true));
    await waitFor(() => {
      const prev = JSON.parse(String(f.mock.calls.filter(([u]) => String(u).includes("preview")).at(-1)![1]!.body));
      expect(prev.new_items[0]).toMatchObject({ card_id: "pokemon:a-1", quantity: 2, condition: "NM", variant: "normal" });
    });
  });
});
