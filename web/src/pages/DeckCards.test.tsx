import { beforeEach, describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import DeckCards from "./DeckCards";

const row = (id: string, over: object = {}) => ({ id, card_id: `pokemon:a-${id}`, quantity: 3, language: "en", variant: null, condition: null,
  card: { _id: `pokemon:a-${id}`, name: `Card ${id}`, number: "1", rarity: "Common", set: { name: "Base" }, images: {} }, value: 300, ...over });
const facets = { sets: [{ value: "base1", label: "Base", count: 2 }], rarities: [{ value: "Common", count: 2 }], types: [], languages: [], supertypes: ["Pokémon", "Trainer"] };
const pool = { stacks: 2, cards: 6, value: 3700, unpriced: 1 };
const setup = (extra: Record<string, unknown> = {}) => mockApi({
  "/api/deck-cards/facets": facets, "/api/scan/status": { enabled: false },
  "/api/deck-cards": { total: 2, items: [row("1"), row("2", { value: null })], pool }, ...extra });

beforeEach(() => localStorage.clear());

describe("Deck cards page", () => {
  it("shows the deck-pool value on its own, and 'no price' instead of 0 for unpriced stacks", async () => {
    setup();
    renderPage(<DeckCards />, "/deck-cards");
    expect(await screen.findByText("Card 1")).toBeInTheDocument();
    expect(screen.getByText("Selling deck-card value")).toBeInTheDocument();
    expect(screen.getByText(/1 stack without a price/)).toBeInTheDocument();
    expect(screen.getByText("no price")).toBeInTheDocument();
  });

  it("Calculate prices starts the on-demand fetch (nothing is priced automatically)", async () => {
    const fn = setup({ "POST /api/deck-cards/prices": { started: true } });
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    await screen.findByText("Card 1");
    await user.click(screen.getByRole("button", { name: "Calculate prices" }));
    expect(await screen.findByText(/Fetching catalog prices/)).toBeInTheDocument();
    expect(fn.mock.calls.some(([u]) => String(u).includes("/api/deck-cards/prices"))).toBe(true);
  });

  it("sends filters to the API", async () => {
    const fn = setup();
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    await screen.findByText("Card 1");
    await user.type(screen.getByLabelText("Search deck cards"), "pika");
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).includes("q=pika"))).toBe(true));
  });

  it("moves copies back to the collection with a condition", async () => {
    const fn = setup({ "POST /api/deck-cards/1/move-to-collection": { moved: 2, deck_left: 1 } });
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    await user.click(await screen.findByText("Card 1"));
    const form = await screen.findByRole("form", { name: "Move to collection" });
    await user.click(within(form).getByRole("button", { name: "Decrease copies to move" }).closest("div")!.querySelector("button[aria-label='Increase copies to move']")!);
    await user.click(within(form).getByRole("button", { name: "Move" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).includes("/move-to-collection"))).toBe(true));
    const call = fn.mock.calls.find(([u]) => String(u).includes("/move-to-collection"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ quantity: 2, condition: "NM" });
  });

  it("shows which deck holds reserved copies and filters by reservation", async () => {
    const fn = setup({ "/api/deck-cards": { total: 1, items: [row("1", { reserved: 2, free: 1, decks: [{ id: "d1", name: "Fire starter", quantity: 2 }] })], pool } });
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    expect(await screen.findByText("free 1 / reserved 2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Fire starter" })).toHaveAttribute("href", "/decks/d1");
    await user.click(screen.getByRole("combobox", { name: "Reservation" }));
    await user.click(await screen.findByRole("option", { name: "Reserved only" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).includes("reservation=reserved"))).toBe(true));
  });

  it("select-all header ticks every stack on the page", async () => {
    setup();
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    await screen.findByText("Card 1");
    await user.click(screen.getByLabelText("Select all on this page"));
    expect(screen.getByText("2 stacks selected")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Select all \d+ matching/ })).toBeNull();
    await user.click(screen.getByLabelText("Select all on this page"));
    expect(screen.queryByText(/stacks selected/)).toBeNull();
  });

  it("'Select all N matching' picks stacks past the page with the current filters, then moves them to a place", async () => {
    const all = [row("1"), row("2"), row("3")];
    let full = false;
    const fn = mockApi({
      "/api/deck-cards/facets": facets, "/api/scan/status": { enabled: false }, "/api/places": [],
      "/api/deck-cards": () => ({ total: 3, items: full ? all : all.slice(0, 2), pool }),
    });
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    await screen.findByText("Card 1");
    await user.click(screen.getByLabelText("Select all on this page"));
    fn.mockClear();
    full = true;
    await user.click(await screen.findByRole("button", { name: "Select all 3 matching" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).includes("page_size=200"))).toBe(true));
    expect(await screen.findByText("3 stacks selected")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move to place" })).toBeInTheDocument();
  });
});
