import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import DataTab from "../trade/Sold";
import { groupExits } from "../../lib/exits";

const ex = (id: string, over: object = {}) => ({ id, card_id: `pokemon:a-${id}`, quantity: 1, reason: "sold", price: 300, currency: "EUR", date: "2026-12-07", note: null,
  created_at: "2026-12-07T10:00:00Z", platform: "vinted", realised: null, total: 300, bundle_id: null, card: { name: `Card ${id}`, number: "1", set: "Base", image: null }, ...over });

const rows = [ex("e1"), ex("b1", { bundle_id: "B", total: 267, price: 267, realised: 100 }), ex("b2", { bundle_id: "B", total: 933, price: 933, quantity: 3 }), ex("e2", { price: 50, total: 50 })];
const bundle = { id: "B", kind: "sale", status: "ok", total: 1200, currency: "EUR", date: "2026-12-07", reference_total: 1350, adjustment: 150, note: "offer 10, counter 12", members: [] };

// Step 20B: the Sold page reads GET /api/trade/sold (same rows as /api/collection/exits, plus paging + totals)
const sold = (items: object[]) => ({ items, total_lines: items.length, totals: { cards: 0, received: 0, realised_known: 0, currency_other: {} } });

const setup = () => mockApi({
  "/api/collection/sales/report": { by_status: {}, listed_value: 0, platforms: {}, sold: { sales: 3, bundles: 1, cards: 5, revenue: 1550, net: 1450, fees: 50, shipping: 50, realised: 100, realised_known: 1, avg_days_to_sell: null } },
  "/api/trade/sold": sold(rows), "/api/collection/bundles": [bundle], "/api/photos": { count: 0, bytes: 0 }, "/api/publish": [] });

describe("bundle history (18F)", () => {
  it("groupExits folds the rows of one bundle into a line at the first row's place", () => {
    const g = groupExits(rows as any, [bundle as any]);
    expect(g.map((l) => l.kind)).toEqual(["exit", "bundle", "exit"]);
    expect((g[1] as any).rows).toHaveLength(2);
    expect((g[1] as any).record.total).toBe(1200);
  });
  it("shows one bundle line with the total and discount, opens the members; the report counts it once", async () => {
    setup();
    renderPage(<DataTab />);
    const line = (await screen.findByText("Bundle of 2")).closest("li")!;
    expect(line.textContent).toMatch(/4 cards/);
    expect(line.textContent).toMatch(/Sold €12\.00/);
    expect(line.textContent).toMatch(/discount €1\.50/);
    expect(line.textContent).toMatch(/offer 10, counter 12/);
    await userEvent.click(within(line).getByText("Bundle of 2"));
    expect(within(line).getByText("€9.33")).toBeTruthy();
    expect(within(line).getByText(/Card b1/)).toBeTruthy();
    expect(await screen.findByText("(incl. 1 bundle)")).toBeTruthy();
    expect(screen.getAllByText(/Card e1|Card e2/).length).toBe(2);   // single sales stay their own lines
  });
  it("shows Received next to Sold in the Sales section", async () => {
    setup();
    renderPage(<DataTab />);
    const rec = await screen.findByText("Received");
    expect(rec.parentElement!.textContent).toMatch(/€14\.50/);
  });
  it("shows which copy left and that it was published, on single lines and bundle members, and received on the bundle line", async () => {
    const withCopies = [ex("e1", { copies: [2], published_on: ["vinted"], quantity: 1 }),
      ex("b1", { bundle_id: "B", total: 267, price: 267, copies: [1, 3], published_on: ["vinted"], quantity: 2, net: 240 }),
      ex("b2", { bundle_id: "B", total: 933, price: 933, net: 910 }), ex("e2", { price: 50, total: 50 })];
    mockApi({
      "/api/collection/sales/report": { by_status: {}, listed_value: 0, platforms: {}, sold: { sales: 3, bundles: 1, cards: 5, revenue: 1550, net: 1450, fees: 0, shipping: 0, realised: null, realised_known: 0, avg_days_to_sell: null } },
      "/api/trade/sold": sold(withCopies), "/api/collection/bundles": [{ ...bundle, net: 1050 }], "/api/photos": { count: 0, bytes: 0 }, "/api/publish": [] });
    renderPage(<DataTab />);
    const single = (await screen.findByText("Card e1")).closest("li")!;
    expect(single.textContent).toMatch(/copy 2/);
    expect(single.textContent).toMatch(/was published on vinted/);
    const e2 = screen.getByText("Card e2").closest("li")!;
    expect(e2.textContent).not.toMatch(/copy|published/);          // old row: nothing invented
    const line = screen.getByText("Bundle of 2").closest("li")!;
    expect(line.textContent).toMatch(/Sold €12\.00/);
    expect(line.textContent).toMatch(/received €10\.50/);
    await userEvent.click(within(line).getByText("Bundle of 2"));
    const m1 = within(line).getByText(/Card b1/).closest("li")!;
    expect(m1.textContent).toMatch(/copies 1, 3/);
    expect(m1.textContent).toMatch(/was published on vinted/);
    expect(within(line).getByText(/Card b2/).closest("li")!.textContent).not.toMatch(/copy|published/);
  });
});
