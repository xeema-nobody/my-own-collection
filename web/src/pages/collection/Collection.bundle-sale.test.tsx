import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Collection from "./Collection";

const summary: any = { cards: 3, distinct: 2, value: 9000, cost: 3000, pl: 2000, pl_ex_pulled: 1000, cost_missing: 0, cost_basis_cost: 3000,
  cost_basis_cost_ex_pulled: 3000, unpriced: 0, needs_price: 0, no_data: 0, ref_raw_value: 0, estimated: 0, by_source: {}, value_by_kind: {} };
const k = { ...summary, units: 3, stacks: 2 };
Object.assign(summary, { singles: k, slabs: k, own: { singles: { stacks: 1, units: 4, value: 8000, cost: 0, unpriced: 0 } } });
const row = (id: string, card: string, quantity = 1, ownership?: string) => ({ id, card_id: card, quantity, language: "en", condition: "NM", grading: null, variant: null,
  ownership, card: { name: `Card ${id}`, number: "1", set: { name: "Base" }, images: {} }, value: 5000, cost: 3000, pl: 2000, price_kind: "market",
  needs_price: false, sources: {}, acquired: null });

// a server stand-in: weights 2000 / 1000 unless typed, shares in proportion (the real maths is tested in the backend)
const preview = (init?: RequestInit) => {
  const b = JSON.parse(String(init?.body));
  const w = b.items.map((i: any) => i.weight ?? (i.id === "s1" ? 2000 : 1000));
  const sum = w.reduce((a: number, c: number) => a + c, 0);
  const shares = w.map((x: number) => Math.floor(b.total * x / sum));
  shares[0] += b.total - shares.reduce((a: number, c: number) => a + c, 0);
  return { kind: "sale", total: b.total, currency: "EUR", date: "2026-12-07", reference_total: sum, adjustment: sum - b.total,
    adjustment_pct: Math.round((sum - b.total) / sum * 1000) / 10, errors: [], ok: true, realised: shares[0] - 500, delist: ["cardmarket"],
    items: b.items.map((i: any, n: number) => ({ id: i.id, name: `Card ${i.id}`, quantity: 1, weight: w[n], weight_source: i.weight ? "manual" : "listing",
      share: shares[n], per_copy: shares[n], realised: n === 0 ? shares[0] - 500 : null, errors: [] })) };
};

const setup = (extra: Record<string, unknown> = {}) => mockApi({
  "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/admin/jobs": [],
  "/api/collection": { items: [row("s1", "pokemon:a-1"), row("s2", "pokemon:a-2"), row("s3", "pokemon:a-3", 1, "own")], total: 3 },
  "POST /api/collection/bundles/sale/preview": preview, ...extra });

describe("Sell as bundle (18D)", () => {
  it("needs two picked stacks and is hidden when an own row is picked", async () => {
    setup();
    renderPage(<Collection />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Select Card s1/ }));
    expect(screen.queryByRole("button", { name: "Sell as bundle" })).toBeNull();
    await userEvent.click(screen.getByRole("checkbox", { name: /Select Card s2/ }));
    expect(screen.getByRole("button", { name: "Sell as bundle" })).toBeTruthy();
    await userEvent.click(screen.getByRole("checkbox", { name: /Select Card s3/ }));
    expect(screen.queryByRole("button", { name: "Sell as bundle" })).toBeNull();
  });

  it("shows the server's shares, re-previews on a typed weight, confirms with the exact body and shows the delist notice", async () => {
    const posted: any[] = [];
    setup({ "POST /api/collection/bundles/sale": (init?: RequestInit) => { posted.push(JSON.parse(String(init?.body)));
      return { id: "b1", kind: "sale", status: "ok", total: 2400, currency: "EUR", date: "2026-12-07", reference_total: 3000, adjustment: 600, realised: 1100, delist: ["cardmarket"],
        members: [{ stack_id: "s1", name: "Card s1", share: 1600 }, { stack_id: "s2", name: "Card s2", share: 800 }] }; } });
    renderPage(<Collection />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Select Card s1/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Select Card s2/ }));
    await userEvent.click(screen.getByRole("button", { name: "Sell as bundle" }));
    const dlg = await screen.findByRole("dialog");
    expect(within(dlg).getByRole("button", { name: /Sell bundle/ })).toHaveProperty("disabled", true);   // no total yet
    await userEvent.clear(within(dlg).getByLabelText("Bundle total"));
    await userEvent.type(within(dlg).getByLabelText("Bundle total"), "24");
    await within(dlg).findAllByText("€16.00");   // 20 + 10 sold for 24: 16 and 8
    expect(within(dlg).getAllByText("€8.00").length).toBeGreaterThan(0);
    const sum = within(dlg).getByLabelText("Bundle summary");
    expect(sum.textContent).toMatch(/discount/);
    expect(sum.textContent).toMatch(/€6\.00/);
    expect(sum.textContent).toMatch(/cardmarket/);
    // typing a weight re-previews with that weight
    const w = within(dlg).getByLabelText(/Weight of Card s2/);
    await userEvent.clear(w);
    await userEvent.type(w, "20");
    await waitFor(() => expect(within(dlg).getAllByText("€12.00").length).toBeGreaterThan(0));   // 24 split 20 / 20
    await userEvent.clear(w);
    await userEvent.type(w, "10");
    await within(dlg).findAllByText("€16.00");
    await waitFor(() => expect(within(dlg).getByRole("button", { name: /Sell bundle for €24\.00/ })).toHaveProperty("disabled", false));
    await userEvent.click(within(dlg).getByRole("button", { name: /Sell bundle for €24\.00/ }));
    await within(dlg).findByText(/Sold 2 stacks together for €24\.00/);
    expect(posted).toHaveLength(1);
    expect(posted[0]).toMatchObject({ total: 2400, platform: "vinted", items: [{ id: "s1" }, { id: "s2", weight: 1000 }] });
    expect(within(dlg).getByText(/Delist from: cardmarket/)).toBeTruthy();
  });

  it("blocks the confirm and shows the error while an item has no price, and shows a server failure", async () => {
    setup({ "POST /api/collection/bundles/sale/preview": () => ({ kind: "sale", total: 1000, currency: "EUR", date: "2026-12-07", reference_total: null,
      adjustment: null, adjustment_pct: null, ok: false, errors: [{ id: "s2", name: "Card s2", code: 422, msg: "no listing price or value: type a weight" }],
      items: [{ id: "s1", name: "Card s1", quantity: 1, weight: 1000, weight_source: "listing", errors: [] },
        { id: "s2", name: "Card s2", quantity: 1, weight: null, weight_source: "missing", errors: [{ code: 422, msg: "no listing price or value: type a weight" }] }] }) });
    renderPage(<Collection />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Select Card s1/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Select Card s2/ }));
    await userEvent.click(screen.getByRole("button", { name: "Sell as bundle" }));
    const dlg = await screen.findByRole("dialog");
    await userEvent.clear(within(dlg).getByLabelText("Bundle total"));
    await userEvent.type(within(dlg).getByLabelText("Bundle total"), "10");
    await within(dlg).findByText(/type a weight/);
    expect(within(dlg).getByText("No price")).toBeTruthy();
    expect(within(dlg).getByRole("button", { name: /Sell bundle/ })).toHaveProperty("disabled", true);
  });
});
