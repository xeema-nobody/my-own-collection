import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import Collection from "./Collection";

const summary: any = { cards: 3, distinct: 2, value: 9000, cost: 3000, pl: 2000, pl_ex_pulled: 1000, cost_missing: 0, cost_basis_cost: 3000,
  cost_basis_cost_ex_pulled: 3000, unpriced: 0, needs_price: 0, no_data: 0, ref_raw_value: 0, estimated: 0, by_source: {}, value_by_kind: {} };
const k = { ...summary, units: 3, stacks: 2 };
Object.assign(summary, { singles: k, slabs: k, own: { singles: { stacks: 1, units: 4, value: 8000, cost: 0, unpriced: 0 } }, other: k });
const row = (id: string, card: string, extra: any = {}) => ({ id, card_id: card, quantity: 1, language: "en", condition: "NM", grading: null, variant: null,
  card: { name: `Card ${id}`, number: "1", set: { name: "Base" }, images: {}, ...(extra.card ?? {}) }, value: 5000, cost: null, pl: null, price_kind: "market",
  needs_price: false, sources: {}, acquired: extra.acquired ?? null });

// stand-in for the server: reference 2500 / 2000, "s3" has no price until the unit price is saved; shares proportional
let unitSaved = false;
const preview = (init?: RequestInit) => {
  const b = JSON.parse(String(init?.body));
  const ref: Record<string, number | null> = { s1: 2500, s2: 2000, s3: unitSaved ? 2000 : null };
  const items = b.items.map((i: any) => { const w = i.weight ?? ref[i.id]; return { id: i.id, name: `Card ${i.id}`, quantity: 1, weight: w, weight_source: i.weight ? "manual" : w == null ? "missing" : "value",
    errors: w == null ? [{ code: 422, msg: "no reference price: fetch it or type one" }] : [], replaces: i.id === "s2" ? 400 : null, replaces_currency: "EUR" }; });
  const ok = items.every((i: any) => i.weight != null);
  if (ok) { const sum = items.reduce((a: number, i: any) => a + i.weight, 0); const sh = items.map((i: any) => Math.floor(b.total * i.weight / sum));
    sh[0] += b.total - sh.reduce((a: number, c: number) => a + c, 0);
    items.forEach((i: any, n: number) => Object.assign(i, { weight_total: i.weight, share: sh[n], per_copy: sh[n], rounding: 0 })); }
  return { kind: "purchase", total: b.total, currency: "EUR", date: "2026-12-07", ok, reference_total: ok ? items.reduce((a: number, i: any) => a + i.weight, 0) : null,
    adjustment: ok ? items.reduce((a: number, i: any) => a + i.weight, 0) - b.total : null, adjustment_pct: ok ? 23.1 : null, replaces: 1, items,
    errors: items.flatMap((i: any) => i.errors.map((e: any) => ({ id: i.id, name: i.name, ...e }))) };
};

const setup = (extra: Record<string, unknown> = {}) => mockApi({
  "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/admin/jobs": [],
  "/api/collection": { items: [row("s1", "pokemon:a-1"), row("s2", "pokemon:a-2", { acquired: { type: "purchased", price: 400, currency: "EUR", bundle_id: "b0" } }),
    row("s3", "pokemon:a-3", { card: { kind: "other" } })], total: 3 },
  "POST /api/collection/bundles/purchase/preview": preview, ...extra });

const pick = async (...ids: string[]) => { for (const id of ids) await userEvent.click(await screen.findByRole("checkbox", { name: new RegExp(`Select Card ${id}`) })); };

describe("Bundle purchase (18E)", () => {
  it("is offered from two picked stacks, previews costs and confirms with the exact body", async () => {
    const posted: any[] = [];
    setup({ "POST /api/collection/bundles/purchase": (init?: RequestInit) => { posted.push(JSON.parse(String(init?.body)));
      return { id: "b1", kind: "purchase", status: "ok", total: 5000, currency: "EUR", date: "2026-12-07", reference_total: 4500, adjustment: -500,
        members: [{ stack_id: "s1", name: "Card s1", per_copy: 2778 }, { stack_id: "s2", name: "Card s2", per_copy: 2222 }] }; } });
    renderPage(<Collection />);
    await pick("s1");
    expect(screen.queryByRole("button", { name: "Bundle purchase" })).toBeNull();
    await pick("s2");
    await userEvent.click(screen.getByRole("button", { name: "Bundle purchase" }));
    const dlg = await screen.findByRole("dialog");
    expect(within(dlg).getByRole("button", { name: /Set costs/ })).toHaveProperty("disabled", true);
    await userEvent.type(within(dlg).getByLabelText("Paid for the bundle"), "50");
    await userEvent.type(within(dlg).getByLabelText("Bought from"), "Vinted seller");
    await within(dlg).findByText("€27.78");   // 50 x 25 / 45
    expect(within(dlg).getByText(/replaces €4\.00/)).toBeTruthy();
    const sum = within(dlg).getByLabelText("Bundle summary");
    expect(sum.textContent).toMatch(/Real value €45\.00/);
    await waitFor(() => expect(within(dlg).getByRole("button", { name: /Set costs for €50\.00/ })).toHaveProperty("disabled", false));
    await userEvent.click(within(dlg).getByRole("button", { name: /Set costs for €50\.00/ }));
    await within(dlg).findByText(/Cost set on 2 stacks/);
    expect(posted).toEqual([expect.objectContaining({ total: 5000, source: "Vinted seller", items: [{ id: "s1" }, { id: "s2" }] })]);
  });

  it("a missing price: fetch button for cards, inline unit price for Others, confirm blocked until priced", async () => {
    const fetched: any[] = []; const saved: any[] = [];
    unitSaved = false;
    setup({ "POST /api/admin/prices/fetch": (init?: RequestInit) => { fetched.push(JSON.parse(String(init?.body))); return { started: true, cards: 1 }; },
      "PATCH /api/collection/s3": (init?: RequestInit) => { saved.push(JSON.parse(String(init?.body))); unitSaved = true; return {}; } });
    renderPage(<Collection />);
    await pick("s1", "s3");
    await userEvent.click(screen.getByRole("button", { name: "Bundle purchase" }));
    const dlg = await screen.findByRole("dialog");
    await userEvent.type(within(dlg).getByLabelText("Paid for the bundle"), "30");
    await within(dlg).findByText(/without a reference price/);
    expect(within(dlg).getByText("No price")).toBeTruthy();
    expect(within(dlg).getByRole("button", { name: /Set costs/ })).toHaveProperty("disabled", true);
    // Others have no scraped price: the fetch button has nothing to fetch, the inline box writes the unit price
    expect(within(dlg).queryByRole("button", { name: "Fetch missing prices" })).toBeNull();
    await userEvent.type(within(dlg).getByLabelText(/Unit price of Card s3/), "20");
    await userEvent.click(within(dlg).getByRole("button", { name: /Save price of Card s3/ }));
    await waitFor(() => expect(saved).toEqual([{ unit_price: 2000 }]));
    await waitFor(() => expect(within(dlg).getByRole("button", { name: /Set costs for €30\.00/ })).toHaveProperty("disabled", false));
    expect(fetched).toEqual([]);
  });

  it("a typed reference price for a card with no price lets the bundle go through", async () => {
    unitSaved = false;
    const fetched: any[] = [];
    setup({ "/api/collection": { items: [row("s1", "pokemon:a-1"), row("s3", "pokemon:a-3")], total: 2 },
      "POST /api/admin/prices/fetch": (init?: RequestInit) => { fetched.push(JSON.parse(String(init?.body))); return { started: true, cards: 1 }; } });
    renderPage(<Collection />);
    await pick("s1", "s3");
    await userEvent.click(screen.getByRole("button", { name: "Bundle purchase" }));
    const dlg = await screen.findByRole("dialog");
    await userEvent.type(within(dlg).getByLabelText("Paid for the bundle"), "30");
    await within(dlg).findByText(/without a reference price/);
    await userEvent.click(within(dlg).getByRole("button", { name: "Fetch missing prices" }));   // a card: can be fetched
    await waitFor(() => expect(fetched).toEqual([{ cards: ["pokemon:a-3"] }]));
    await userEvent.type(within(dlg).getByLabelText(/Reference price of Card s3/), "20");
    await within(dlg).findByText("Typed");
    await waitFor(() => expect(within(dlg).getByRole("button", { name: /Set costs for €30\.00/ })).toHaveProperty("disabled", false));
  });

  it("shows the Bundle badge on a stack whose cost came from a bundle", async () => {
    setup({ "/api/collection/s2/history": [], "/api/collection/s2/photos": [] });
    renderPage(<Collection />);
    await userEvent.click(await screen.findByRole("button", { name: "Details for Card s2" }));
    const sec = await screen.findByLabelText("Cost and acquisition");
    expect(within(sec).getByText("Bundle")).toBeTruthy();
  });
});
