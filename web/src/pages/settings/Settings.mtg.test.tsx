import { beforeEach, describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import { GameProvider } from "../../lib/game";
import { setApiGame } from "../../lib/api";
import Settings from "./Settings";

const GAMES = {
  default: "pokemon",
  games: [{ id: "pokemon", label: "Pokémon", decks: true, deck_cards: true }, { id: "mtg", label: "Magic: The Gathering", decks: false, deck_cards: true }],
  planned: [],
};
const live = [
  { id: "mh3", name: "Modern Horizons 3", series: "draft_innovation", release_date: "2024-06-14", total: 303, code: "MH3", imported: 0 },
  { id: "c21", name: "Commander 2021", series: "commander", release_date: "2021-04-23", total: 330, code: "C21", imported: 12 },
];
const routes = {
  "/api/games": GAMES, "/api/admin/status": { base_currency: "EUR", scheduler_enabled: false, price_sources: [] },
  "/api/sets": [{ external_id: "c21", name: "Commander 2021", series: "commander", release_date: "2021-04-23", cards_total: 12, cards_expected: 330, cards_missing: 318, cards_priced: 0 }],
  "/api/admin/jobs": [], "/api/admin/fetcher-status": { up: false },
  "/api/admin/catalog/available-sets": live, "POST /api/admin/catalog/import": { started: true },
  "POST /api/admin/prices/refresh": { started: true },
};

beforeEach(() => { localStorage.clear(); localStorage.setItem("moc.game", "mtg"); setApiGame("mtg"); });

describe("Settings for MTG", () => {
  it("lists the provider's sets even when none are stored, merged with stored counts", async () => {
    mockApi(routes);
    renderPage(<GameProvider><Settings /></GameProvider>);
    await userEvent.type(await screen.findByLabelText("Filter sets"), "modern");
    expect(await screen.findByText("Modern Horizons 3")).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Filter sets"));
    await userEvent.type(screen.getByLabelText("Filter sets"), "commander");
    expect(await screen.findByText("318 missing")).toBeInTheDocument();   // stored row wins over the live row
  });

  it("imports with tcg=mtg and refreshes prices for mtg only", async () => {
    const f = mockApi(routes);
    renderPage(<GameProvider><Settings /></GameProvider>);
    await userEvent.type(await screen.findByLabelText("Filter sets"), "modern");
    await userEvent.click(await screen.findByRole("checkbox", { name: "Select Modern Horizons 3" }));
    await userEvent.click(screen.getByRole("button", { name: "Import selected" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Refresh tracked prices" })[1]);
    const urls = f.mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/catalog/import") && u.includes("tcg=mtg") && u.includes("sets=mh3"))).toBe(true);
    expect(urls.some((u) => u.includes("/prices/refresh") && u.includes("tcg=mtg"))).toBe(true);
  });

  it("hides the Pokémon-only sections", async () => {
    mockApi(routes);
    renderPage(<GameProvider><Settings /></GameProvider>);
    await screen.findByLabelText("Filter sets");
    expect(screen.queryByText("Japanese sets")).not.toBeInTheDocument();
    expect(screen.queryByText("Deck data")).not.toBeInTheDocument();
    expect(screen.queryByText("Card images")).not.toBeInTheDocument();
  });

  it("prices tab: no scraped-source controls, says where MTG prices come from", async () => {
    mockApi(routes);
    renderPage(<GameProvider><Settings /></GameProvider>, "/settings?tab=prices");
    expect(await screen.findByText(/prices come from scryfall/i)).toBeInTheDocument();
    expect(screen.queryByText("Price fetching")).not.toBeInTheDocument();
    expect(screen.queryByText("Fetch all prices")).not.toBeInTheDocument();
  });
});
