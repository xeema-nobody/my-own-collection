import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import SellDecks from "./SellDecks";

const deck = { id: "d1", name: "Fire starter", level: "beginner", power: "casual", theme: "Fire", notes: null, energy: { Fire: 12 }, allow_missing: false, random_eligible: false,
  total: 60, ready: true, verdict: "Playable", estimate: { value: 1234, unpriced: 0 }, updated_at: "2026-11-14T00:00:00Z" };
const listing = (over = {}) => ({ id: "l1", kind: "single", deck_ids: ["d1"], decks: [{ id: "d1", name: "Fire starter" }], level: null, discount_pct: 10, title: "Pokémon deck 60 cards: Fire starter",
  description: "Ready-to-play deck", price: 1300, currency: "EUR", category: "Card decks", parcel: "medium", condition: "Good", state: "draft", url: null, photos: 0, ...over });
const settings = { factor: 1, floor_beginner: 500, floor_intermediate: 1000, floor_advanced: 2000 };

describe("SellDecks", () => {
  it("drafts a listing from a ready deck", async () => {
    const fn = mockApi({ "POST /api/deck-listings": listing(), "/api/deck-listings/settings": settings, "/api/deck-listings/exits": [], "/api/deck-listings": [], "/api/decks": [deck] });
    renderPage(<SellDecks />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Fire starter/ }));
    await userEvent.click(screen.getByRole("button", { name: "Draft listing" }));
    await waitFor(() => expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "POST")).toBe(true));
    const call = fn.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "POST")!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toMatchObject({ kind: "single", deck_ids: ["d1"] });
  });

  it("queue needs a photo; sale warns the cards are used up and sends cents", async () => {
    const fn = mockApi({ "POST /api/deck-listings/l1/sell": { sold: true, decks: ["Fire starter"], realised: 1550, cards_consumed: 48 },
      "/api/deck-listings/l1/photos": [], "/api/deck-listings/settings": settings, "/api/deck-listings/exits": [], "/api/deck-listings": [listing()], "/api/decks": [deck] });
    renderPage(<SellDecks />);
    expect(await screen.findByRole("button", { name: "Queue for Vinted" })).toBeDisabled();
    expect(screen.getByText("Add at least one photo to queue.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Mark sold" }));
    expect(screen.getByText(/reserved cards leave Deck cards for good/)).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Sold price"));
    await userEvent.type(screen.getByLabelText("Sold price"), "20");
    await userEvent.type(screen.getByLabelText("Sale fees"), "1,5");
    await userEvent.click(screen.getByRole("button", { name: "Confirm sale" }));
    expect(await screen.findByText(/48 cards used, realised/)).toBeInTheDocument();
    const call = fn.mock.calls.find(([u]) => String(u).includes("/l1/sell"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ price: 2000, fees: 150 });
  });

  it("Republish on Vinted only for a draft with a Vinted link and photos, and queues with republish=true", async () => {
    const withLink = { ...listing({ url: "x" }), url: "https://www.vinted.nl/items/5-deck", photos: 1 };
    const fn = mockApi({ "POST /api/deck-listings/l1/queue": { id: "q1", mode: "republish" }, "PATCH /api/deck-listings/l1": withLink,
      "/api/deck-listings/l1/photos": [], "/api/deck-listings/settings": settings, "/api/deck-listings/exits": [], "/api/deck-listings": [withLink], "/api/decks": [deck] });
    vi.stubGlobal("open", vi.fn(() => ({})));
    renderPage(<SellDecks />);
    await userEvent.click(await screen.findByRole("button", { name: "Republish on Vinted" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).includes("/l1/queue?republish=true"))).toBe(true));
  });
});
