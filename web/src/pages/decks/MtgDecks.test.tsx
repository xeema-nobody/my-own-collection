import { beforeEach, describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";
import { mockApi, renderPage } from "../../test/utils";
import { GameProvider } from "../../lib/game";
import Decks from "./Decks";

const head = { id: "d1", name: "Vamps", power: "mid", theme: null, notes: null, commanders: [{ stack_id: "c1", name: "Edgar Markov", image: null }], identity: ["R", "W", "B"],
  basic_fill: {}, total: 83, ready: false, verdict: "Not ready: 83 / 100 cards: 17 to add", estimate: { value: null, unpriced: 3 }, updated_at: "2026-11-26T00:00:00Z" };
const games = { default: "pokemon", games: [{ id: "pokemon", label: "Pokémon", decks: true, deck_cards: true, deck_kind: "pokemon" }, { id: "mtg", label: "Magic", decks: true, deck_cards: true, deck_kind: "commander" }], planned: [] };
const page = () => renderPage(<GameProvider><Routes><Route path="/decks" element={<Decks />} /></Routes></GameProvider>, "/decks");

beforeEach(() => localStorage.clear());

describe("Decks page by deck kind", () => {
  it("shows Commander decks (n / 100, commander, identity) when Magic is selected", async () => {
    localStorage.setItem("moc.game", "mtg");
    mockApi({ "/api/games": games, "/api/mtg-decks": [head] });
    page();
    expect(await screen.findByText("Vamps")).toBeInTheDocument();
    expect(screen.getByText("83 / 100")).toBeInTheDocument();
    expect(screen.getByText("Edgar Markov")).toBeInTheDocument();
    expect(screen.getByText("no price")).toBeInTheDocument();
  });

  it("keeps the Pokémon builder for Pokémon", async () => {
    mockApi({ "/api/games": games, "/api/decks": [] });
    page();
    expect(await screen.findByText(/Casual 60-card decks/)).toBeInTheDocument();
  });
});
