import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { mockApi, renderPage } from "../../test/utils";
import SoldHistory from "./SoldHistory";

const ex = (id: string, over: object = {}) => ({ id, card_id: "pokemon:a-1", quantity: 1, reason: "sold", price: 400, currency: "EUR", date: "2026-12-07", note: null,
  created_at: "2026-12-07T10:00:00Z", platform: "vinted", realised: null, total: 400, net: 400, bundle_id: null, card: null, ...over });

describe("stack drawer: Sold history (18L)", () => {
  it("lists this card's exits from /exits?card_id with copy, published-on, received and bundle", async () => {
    const f = mockApi({ "/api/collection/exits": [ex("e1", { copies: [2], published_on: ["vinted"], fees: 50, shipping_paid: 100, net: 250 }),
      ex("e2", { reason: "gifted", price: null, total: null, net: null }), ex("e3", { bundle_id: "B", total: 267, net: 267 })] });
    renderPage(<SoldHistory cardId="pokemon:a-1" />);
    await screen.findByRole("heading", { name: "Sold" });
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0].textContent).toMatch(/Sold €4\.00/);
    expect(items[0].textContent).toMatch(/received €2\.50/);
    expect(items[0].textContent).toMatch(/copy 2/);
    expect(items[0].textContent).toMatch(/was published on vinted/);
    expect(items[1].textContent).toMatch(/Gifted/);
    expect(items[2].textContent).toMatch(/in a bundle/);
    expect(String(f.mock.calls[0][0])).toContain("card_id=pokemon%3Aa-1");
  });
  it("renders nothing when the card has no history", async () => {
    mockApi({ "/api/collection/exits": [] });
    const { container } = renderPage(<SoldHistory cardId="pokemon:a-1" />);
    await new Promise((r) => setTimeout(r, 100));
    expect(container.textContent).toBe("");
  });
});
