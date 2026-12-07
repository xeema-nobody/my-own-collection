import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import { GameProvider } from "../../lib/game";
import { setApiGame } from "../../lib/api";
import Scan from "./Scan";

vi.mock("../../lib/scan", async (orig) => ({ ...(await orig<typeof import("../../lib/scan")>()), resizePhoto: vi.fn(async (b: Blob) => b) }));

const BOTH = { games: [{ id: "pokemon", label: "Pokémon", slabs: true }, { id: "mtg", label: "Magic: The Gathering", slabs: false }] };
const GAMES_API = { default: "pokemon", games: [{ id: "pokemon", label: "Pokémon", decks: true }, { id: "mtg", label: "Magic: The Gathering", decks: true }], planned: [] };
const card = { id: "mtg:c21-263", name: "Sol Ring", number: "263", printed_total: 337, set: { id: "c21", name: "Commander 2021" }, year: 2021,
  rarity: "Uncommon", image: null, variants: ["normal", "foil"], price: 150, language: "en", edition_note: null, owned_qty: 0, owned: [] };
const IDENT = { text: "Sol Ring", confidence: "high", names: ["sol ring"], total: 1, cards: [card] };

const page = () => renderPage(<GameProvider><Scan /></GameProvider>, "/scan");

describe("Scan page: games", () => {
  beforeEach(() => { localStorage.clear(); setApiGame("pokemon"); });

  it("shows no game switch with one game", async () => {
    mockApi({ "GET /api/scan/games": { games: [BOTH.games[0]] }, "GET /api/games": GAMES_API, "GET /api/scan/session": { session: null } });
    page();
    expect(await screen.findByRole("radio", { name: "Scan slab" })).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup", { name: "Game" })).not.toBeInTheDocument();
  });

  it("switching to Magic sends the game on the scan calls and hides the slab switch", async () => {
    const api = mockApi({ "GET /api/scan/games": BOTH, "GET /api/games": GAMES_API, "GET /api/scan/session": { session: null }, "POST /api/scan/identify": IDENT });
    const user = userEvent.setup();
    page();
    await user.click(await screen.findByRole("radio", { name: "Magic: The Gathering" }));
    expect(screen.queryByRole("radio", { name: "Scan slab" })).not.toBeInTheDocument();
    expect(localStorage.getItem("moc.game")).toBe("mtg");
    await user.upload(screen.getByLabelText("Take a photo of the card"), new File(["x"], "c.jpg", { type: "image/jpeg" }));
    await user.click(await screen.findByRole("button", { name: /Sol Ring, Commander 2021 263/ }));
    expect(screen.getByRole("radio", { name: "Foil" })).toBeInTheDocument(); // foil is picked on the add sheet, never guessed
    const call = api.mock.calls.find(([u]) => String(u).includes("/api/scan/identify"))!;
    expect(new Headers((call[1] as RequestInit).headers).get("X-Moc-Game")).toBe("mtg");
    expect(String(call[0])).not.toContain("slab=1");
  });

  it("a remembered slab mode scans raw for a game without a slab reader", async () => {
    localStorage.setItem("scan.mode", "slab"); localStorage.setItem("moc.game", "mtg");
    mockApi({ "GET /api/scan/games": BOTH, "GET /api/games": GAMES_API, "GET /api/scan/session": { session: null } });
    page();
    expect(await screen.findByRole("radio", { name: "Scan raw", checked: true })).toBeInTheDocument();
  });
});
