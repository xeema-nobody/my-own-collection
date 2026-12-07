import { beforeEach, describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { mockApi, renderPage } from "../../test/utils";
import Decks from "./Decks";

const head = { id: "d1", name: "Fire starter", level: "beginner", power: "casual", theme: "Fire", notes: null, energy: { Fire: 12 }, allow_missing: false,
  total: 14, ready: false, verdict: "Not ready: 14 / 60 cards (46 to add)", estimate: { value: null, unpriced: 1 }, updated_at: "2026-11-13T00:00:00Z" };
const full = { ...head, cards: [{ stack_id: "s1", card_id: "pokemon:a-1", variant: null, quantity: 2, max: 3, stack_quantity: 3, name: "Charmander", supertype: "Pokémon",
  subtypes: ["Basic"], value: null, unit: null, image: null, set: "Base", number: "4" }] };
const report = { counts: { total: 14, pokemon: 2, trainer: 0, energy: 12, basic_energy: 12, cards: 2 }, errors: [{ code: "size", text: "14 / 60 cards (46 to add)" }],
  warnings: [{ code: "line_gap", text: "Charizard evolves from Charmeleon, which is not in the deck" }], info: [], weak: [], suggestions: [{ card_id: "c", name: "Charmeleon", free: 2, why: "completes the line of Charizard" }],
  suggested_level: "intermediate", suggested_power: "casual", ready: false, verdict: head.verdict, estimate: { value: null, unpriced: 1 } };
const page = () => renderPage(<Routes><Route path="/decks" element={<Decks />} /><Route path="/decks/:id" element={<Decks />} /></Routes>, "/decks");

beforeEach(() => localStorage.clear());

describe("Decks", () => {
  it("lists decks with n / 60, unpriced shown as no price", async () => {
    mockApi({ "/api/decks": [head] });
    page();
    expect(await screen.findByText("Fire starter")).toBeInTheDocument();
    expect(screen.getByText("14 / 60")).toBeInTheDocument();
    expect(screen.getByText("no price")).toBeInTheDocument();
    expect(screen.getByText("Not ready")).toBeInTheDocument();
  });

  it("creates a deck and opens the editor with the live report", async () => {
    const fn = mockApi({ "POST /api/decks": full, "/api/decks/d1/report": report, "/api/decks/d1": full, "/api/decks": [], "/api/deck-cards": { total: 0, items: [], pool: {} } });
    const user = userEvent.setup();
    page();
    await user.type(await screen.findByLabelText("New deck name"), "Fire starter");
    await user.click(screen.getByRole("button", { name: "Create deck" }));
    expect(await screen.findByText("Charmander")).toBeInTheDocument();
    expect(await screen.findByText(/Charizard evolves from Charmeleon/)).toBeInTheDocument();
    expect(screen.getByText(/Charmeleon \(2 free\)/)).toBeInTheDocument();
    expect(screen.getByText(/Playtest unlocks at 60 cards/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start" })).toBeNull();
    expect(fn.mock.calls.some(([u, i]) => String(u).endsWith("/api/decks") && (i as RequestInit)?.method === "POST")).toBe(true);
  });

  it("changing a copies stepper sends the whole card list; add from free cards works", async () => {
    const fn = mockApi({ "PUT /api/decks/d1/cards": full, "/api/decks/d1/report": report, "/api/decks/d1": full,
      "/api/deck-cards": { total: 1, items: [{ id: "s2", quantity: 1, free: 1, card: { name: "Pikachu", set: { name: "Base" }, number: "5", supertype: "Pokémon" } }], pool: {} } });
    const user = userEvent.setup();
    renderPage(<Routes><Route path="/decks/:id" element={<Decks />} /></Routes>, "/decks/d1");
    await user.click(await screen.findByRole("button", { name: "Increase Charmander copies" }));
    await waitFor(() => expect(fn.mock.calls.some(([u, i]) => String(u).includes("/cards") && (i as RequestInit)?.method === "PUT"
      && JSON.parse((i as RequestInit).body as string).cards[0].quantity === 3)).toBe(true));
    await user.click(await screen.findByRole("button", { name: "Add Pikachu" }));
    await waitFor(() => expect(fn.mock.calls.some(([, i]) => (i as RequestInit)?.method === "PUT" && (JSON.parse((i as RequestInit).body as string).cards ?? []).length === 2)).toBe(true));
  });
});
