import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Collection from "./Collection";

const summary: any = { cards: 3, distinct: 2, value: 9000, cost: 3000, pl: 2000, pl_ex_pulled: 1000, cost_missing: 0, cost_basis_cost: 3000,
  cost_basis_cost_ex_pulled: 3000, unpriced: 0, needs_price: 0, no_data: 0, ref_raw_value: 0, estimated: 0, by_source: {}, value_by_kind: {} };
const k = { ...summary, units: 3, stacks: 2 };
Object.assign(summary, { singles: k, slabs: k, own: { singles: { stacks: 1, units: 4, value: 8000, cost: 0, unpriced: 0 } } });
const row = (id: string, card: string, quantity = 1) => ({ id, card_id: card, quantity, language: "en", condition: "NM", grading: null, variant: null,
  card: { name: `Card ${id}`, number: "1", set: { name: "Base" }, images: {} }, value: 5000, cost: 3000, pl: 2000, price_kind: "market",
  needs_price: false, sources: {}, acquired: null });

const posted: any[] = [];
// server stand-in: s1 has 2 copies (copy 1 published on vinted, copy 2 not), s2 has 1 copy; `published` of s1 can be changed per test
let s1Published = [1];
const preview = (init?: RequestInit) => {
  const b = JSON.parse(String(init?.body));
  posted.push(b);
  const items = b.items.map((i: any) => {
    if (i.id === "s2") return { id: "s2", name: "Card s2", quantity: 1, copies: [1], weight: 1000, weight_source: "listing", share: 800, per_copy: 800, errors: [],
      net: 800, available_copies: [{ copy: 1, published: false, platforms: [], ask: null, photos: 0 }], ambiguous: false, published_on: [], closes: [] };
    const chosen: number[] = i.copies ?? [1, 2];
    const closes = chosen.filter((c) => s1Published.includes(c)).map((c) => ({ copy: c, platforms: ["vinted"], photos: 3 }));
    return { id: "s1", name: "Card s1", quantity: chosen.length, copies: chosen, weight: 400, weight_source: "listing", share: 400 * chosen.length, per_copy: 400, errors: [],
      net: 400 * chosen.length, ambiguous: s1Published.length > chosen.length, published_on: closes.length ? ["vinted"] : [], closes,
      available_copies: [1, 2].map((c) => ({ copy: c, published: s1Published.includes(c), platforms: s1Published.includes(c) ? ["vinted"] : [],
        ask: s1Published.includes(c) ? 400 : null, photos: s1Published.includes(c) ? 3 : 1 })) };
  });
  const fees = (b.fees ?? 0) + (b.shipping_paid ?? 0);
  return { kind: "sale", total: b.total, currency: "EUR", date: "2026-12-07", reference_total: 1200, adjustment: 1200 - b.total, adjustment_pct: 0, errors: [], ok: true,
    net: b.total - fees, fees_total: b.fees ?? 0, shipping_total: b.shipping_paid ?? 0, delist: [], items };
};

const setup = (extra: Record<string, unknown> = {}) => { posted.length = 0; return mockApi({
  "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/admin/jobs": [],
  "/api/collection": { items: [row("s1", "pokemon:a-1", 2), row("s2", "pokemon:a-2")], total: 2 },
  "POST /api/collection/bundles/sale/preview": preview, ...extra }); };

async function open() {
  renderPage(<Collection />);
  await userEvent.click(await screen.findByRole("checkbox", { name: /Select Card s1/ }));
  await userEvent.click(screen.getByRole("checkbox", { name: /Select Card s2/ }));
  await userEvent.click(screen.getByRole("button", { name: "Sell as bundle" }));
  return await screen.findByRole("dialog");
}

describe("Sell as bundle: choose copies, net money (18K)", () => {
  it("shows copy chips only for stacks with 2+ copies and selects the published copy by default", async () => {
    s1Published = [1];
    setup();
    const dlg = await open();
    await userEvent.clear(within(dlg).getByLabelText("Bundle total"));
    await userEvent.type(within(dlg).getByLabelText("Bundle total"), "10");
    const c1 = await within(dlg).findByRole("button", { name: /#1 .*Vinted/ });
    const c2 = within(dlg).getByRole("button", { name: /#2 .*not published/ });
    expect(c1.textContent).toMatch(/€4\.00/);
    expect(c1.textContent).toMatch(/3 photos/);
    expect(within(dlg).queryByRole("button", { name: /#1 .*not published/ })).toBeNull();   // the 1-copy stack has no picker
    // the default = the published copy: the dialog re-previews with copies [1]
    await waitFor(() => expect(posted.some((b) => b.items[0].copies?.[0] === 1 && b.items[0].copies.length === 1)).toBe(true));
    await waitFor(() => expect(c1.getAttribute("aria-pressed")).toBe("true"));
    expect(c2.getAttribute("aria-pressed")).toBe("false");
  });

  it("toggling a chip re-previews with the chosen copies and the last chip cannot be switched off", async () => {
    s1Published = [1, 2];
    setup();
    const dlg = await open();
    await userEvent.clear(within(dlg).getByLabelText("Bundle total"));
    await userEvent.type(within(dlg).getByLabelText("Bundle total"), "10");
    const c1 = await within(dlg).findByRole("button", { name: /#1 .*Vinted/ });
    const c2 = within(dlg).getByRole("button", { name: /#2 .*Vinted/ });
    expect(c1.getAttribute("aria-pressed")).toBe("true");        // all published: whole stack, nothing to default
    expect(c2.getAttribute("aria-pressed")).toBe("true");
    await userEvent.click(c1);
    await waitFor(() => expect(posted.at(-1).items[0]).toMatchObject({ id: "s1", copies: [2] }));
    expect(c1.getAttribute("aria-pressed")).toBe("false");
    expect(await within(dlg).findByText(/2 copies are published: choose/)).toBeTruthy();
    await userEvent.click(c2);                                   // the only selected chip stays on
    expect(c2.getAttribute("aria-pressed")).toBe("true");
    await userEvent.click(c1);
    await waitFor(() => expect(posted.at(-1).items[0].copies).toEqual([1, 2]));
  });

  it("uses the buyer-pays labels with the hint and shows You receive from the preview", async () => {
    s1Published = [1];
    setup();
    const dlg = await open();
    expect(within(dlg).getByText("Buyer pays, whole bundle (EUR)")).toBeTruthy();
    expect(within(dlg).getByText(/Leave fees and shipping empty when the buyer pays them \(Vinted\)/)).toBeTruthy();
    await userEvent.clear(within(dlg).getByLabelText("Bundle total"));
    await userEvent.type(within(dlg).getByLabelText("Bundle total"), "12");
    await within(dlg).findByText(/You receive/);
    await waitFor(() => expect(within(dlg).getByLabelText("You receive").textContent).toMatch(/€12\.00/));
    await userEvent.type(within(dlg).getByLabelText("Fees"), "0.50");
    await userEvent.type(within(dlg).getByLabelText("Shipping paid"), "1");
    await waitFor(() => expect(within(dlg).getByLabelText("You receive").textContent).toMatch(/€10\.50/));
  });

  it("result notice: you receive, copy numbers and what was closed on our side", async () => {
    s1Published = [1];
    setup({ "POST /api/collection/bundles/sale": () => ({ id: "b1", kind: "sale", status: "ok", total: 1200, net: 1050, currency: "EUR", date: "2026-12-07",
      reference_total: 1200, adjustment: 0, realised: null, delist: [],
      members: [{ stack_id: "s1", name: "Card s1", copies: [1], quantity: 1, share: 400 }, { stack_id: "s2", name: "Card s2", copies: [1], quantity: 1, share: 800 }],
      closed: [{ name: "Card s1", copies: [1], platforms: ["vinted"] }] }) });
    const dlg = await open();
    await userEvent.clear(within(dlg).getByLabelText("Bundle total"));
    await userEvent.type(within(dlg).getByLabelText("Bundle total"), "12");
    const c2 = await within(dlg).findByRole("button", { name: /#2 .*not published/ });
    await waitFor(() => expect(c2.getAttribute("aria-pressed")).toBe("false"));      // the default (published copy only) is in the preview
    await waitFor(() => expect(within(dlg).getByRole("button", { name: /Sell bundle for €12\.00/ })).toHaveProperty("disabled", false));
    await userEvent.click(within(dlg).getByRole("button", { name: /Sell bundle for €12\.00/ }));
    const note = await within(dlg).findByRole("status");
    expect(note.textContent).toMatch(/Sold 2 stacks together for €12\.00\. You receive €10\.50\./);
    expect(note.textContent).toMatch(/Card s1 copy 1: Vinted listing closed here, copy leaves the collection/);
    expect(note.textContent).not.toMatch(/Card s2 copy/);          // a single-copy stack names no copy
  });
});

describe("Sell as bundle: default total (18K follow-up)", () => {
  it("fills Buyer pays with the server's reference total until the user types, and the copy chips are stacked", async () => {
    s1Published = [1];
    setup();
    const dlg = await open();
    const total = within(dlg).getByLabelText("Bundle total") as HTMLInputElement;
    await waitFor(() => expect(total.value).toBe("12.00"));                       // reference_total 1200 from the preview
    expect(posted[0].total).toBe(0);                                              // probe preview before anything is typed
    await waitFor(() => expect(within(dlg).getByRole("button", { name: /Sell bundle for €12\.00/ })).toHaveProperty("disabled", false));
    expect(within(dlg).getByRole("group", { name: /Copies of Card s1/ }).className).toMatch(/flex-col/);
    await userEvent.clear(total);
    await userEvent.type(total, "9");
    await waitFor(() => expect(posted.at(-1).total).toBe(900));
    expect(total.value).toBe("9");                                                // a typed price is never overwritten
  });
});
