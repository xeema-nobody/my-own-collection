import { describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import DataTab from "./DataTab";
import { groupExits } from "../../lib/exits";

const ex = (id: string, over: object = {}) => ({ id, card_id: `pokemon:a-${id}`, quantity: 1, reason: "sold", price: 300, currency: "EUR", date: "2026-12-07", note: null,
  created_at: "2026-12-07T10:00:00Z", platform: "vinted", realised: null, total: 300, bundle_id: null, card: { name: `Card ${id}`, number: "1", set: "Base", image: null }, ...over });

const rows = [ex("e1"), ex("b1", { bundle_id: "B", total: 267, price: 267, realised: 100 }), ex("b2", { bundle_id: "B", total: 933, price: 933, quantity: 3 }), ex("e2", { price: 50, total: 50 })];
const bundle = { id: "B", kind: "sale", status: "ok", total: 1200, currency: "EUR", date: "2026-12-07", reference_total: 1350, adjustment: 150, note: "offer 10, counter 12", members: [] };

const setup = () => mockApi({
  "/api/collection/sales/report": { by_status: {}, listed_value: 0, platforms: {}, sold: { sales: 3, bundles: 1, cards: 5, revenue: 1550, fees: 0, shipping: 0, realised: 100, realised_known: 1, avg_days_to_sell: null } },
  "/api/collection/exits": rows, "/api/collection/bundles": [bundle], "/api/photos": { count: 0, bytes: 0 }, "/api/publish": [] });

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
});
