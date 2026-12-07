import { beforeEach, describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, useQueryClient } from "@tanstack/react-query";
import { mockApi, renderPage } from "../test/utils";
import App from "../App";
import { GameProvider, useGame } from "./game";
import { api, getApiGame, setApiGame } from "./api";

const ONE = { default: "pokemon", games: [{ id: "pokemon", label: "Pokémon", decks: true }] };
const TWO = { default: "pokemon", games: [{ id: "pokemon", label: "Pokémon", decks: true }, { id: "fake", label: "Fake game", decks: false }] };
const base = { "/api/alerts/unread-count": { count: 0 }, "/api/admin/fetcher-status": { up: false } };

function Probe() {
  const { game, setGame } = useGame();
  return <div><span data-testid="g">{game}</span><button onClick={() => setGame("fake")}>to fake</button></div>;
}

beforeEach(() => { localStorage.clear(); setApiGame("pokemon"); });

describe("api header", () => {
  it("sends X-Moc-Game on every call and follows setApiGame", async () => {
    const f = mockApi({ "/api/collection": { items: [], total: 0 } });
    await api.collection({});
    expect((f.mock.calls[0][1] as RequestInit).headers).toMatchObject({ "X-Moc-Game": "pokemon" });
    setApiGame("fake");
    await api.collection({});
    expect((f.mock.calls[1][1] as RequestInit).headers).toMatchObject({ "X-Moc-Game": "fake" });
    expect(getApiGame()).toBe("fake");
  });
  it("download links carry ?game= (a plain link cannot send a header)", () => {
    setApiGame("fake");
    expect(api.exportCollectionUrl("csv")).toContain("game=fake");
  });
});

describe("GameProvider", () => {
  it("defaults to pokemon and persists a switch", async () => {
    mockApi({ "/api/games": TWO });
    renderPage(<GameProvider><Probe /></GameProvider>);
    expect(screen.getByTestId("g")).toHaveTextContent("pokemon");
    await userEvent.click(screen.getByText("to fake"));
    expect(screen.getByTestId("g")).toHaveTextContent("fake");
    expect(localStorage.getItem("moc.game")).toBe("fake");
    expect(getApiGame()).toBe("fake");
  });
  it("falls back to the default when the stored game is not enabled", async () => {
    localStorage.setItem("moc.game", "mtg");
    mockApi({ "/api/games": ONE });
    renderPage(<GameProvider><Probe /></GameProvider>);
    await waitFor(() => expect(screen.getByTestId("g")).toHaveTextContent("pokemon"));
    expect(getApiGame()).toBe("pokemon");
    expect(localStorage.getItem("moc.game")).toBe("pokemon");
  });
  it("drops cached queries on a switch so the other game never shows", async () => {
    mockApi({ "/api/games": TWO });
    let qc: QueryClient | undefined;
    function Grab() { qc = useQueryClient(); return null; }
    renderPage(<GameProvider><Grab /><Probe /></GameProvider>);
    qc!.setQueryData(["collection", "x"], { items: [1] });
    await userEvent.click(screen.getByText("to fake"));
    expect(qc!.getQueryData(["collection", "x"])).toBeUndefined();
  });
});

describe("nav", () => {
  it("hides the selector with one game and shows Decks", async () => {
    mockApi({ ...base, "/api/games": ONE });
    renderPage(<GameProvider><App /></GameProvider>);
    expect(await screen.findByRole("link", { name: "Decks" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Game" })).not.toBeInTheDocument();
  });
  it("shows the selector with two games and hides the Pokémon-only items for a game without decks", async () => {
    localStorage.setItem("moc.game", "fake");
    mockApi({ ...base, "/api/games": TWO });
    renderPage(<GameProvider><App /></GameProvider>, "/collection/singles");
    expect(await screen.findByRole("combobox", { name: "Game" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("link", { name: "Decks" })).not.toBeInTheDocument());
    expect(screen.queryByRole("link", { name: "Deck cards" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Wishlist" })).toBeInTheDocument();
  });
  it("a direct deck URL is not found in a game without decks", async () => {
    localStorage.setItem("moc.game", "fake");
    mockApi({ ...base, "/api/games": TWO });
    renderPage(<GameProvider><App /></GameProvider>, "/decks");
    await waitFor(() => expect(within(document.body).queryByRole("heading", { name: /not found/i }) ?? screen.queryByText(/not found/i)).toBeTruthy());
  });
});

const MTG = {
  default: "pokemon",
  games: [{ id: "pokemon", label: "Pokémon", decks: true, deck_cards: true }, { id: "mtg", label: "Magic: The Gathering", decks: false, deck_cards: true }],
  planned: [{ id: "yugioh", label: "Yu-Gi-Oh!" }, { id: "lorcana", label: "Disney Lorcana" }],
};

describe("selector with planned games", () => {
  it("shows the selector for one enabled game when others are planned, and lists them as soon", async () => {
    mockApi({ ...base, "/api/games": { default: "pokemon", games: [{ id: "pokemon", label: "Pokémon", decks: true, deck_cards: true }], planned: MTG.planned } });
    renderPage(<GameProvider><App /></GameProvider>);
    await userEvent.click(await screen.findByRole("combobox", { name: "Game" }));
    const soon = await screen.findByRole("option", { name: /Yu-Gi-Oh!.*soon/i });
    expect(soon).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("option", { name: /Disney Lorcana.*soon/i })).toHaveAttribute("aria-disabled", "true");
    expect(screen.getByRole("option", { name: "Pokémon" })).not.toHaveAttribute("aria-disabled", "true");
  });
});

describe("a game with deck cards but no deck builder (MTG)", () => {
  it("shows Deck cards and a Decks link", async () => {
    localStorage.setItem("moc.game", "mtg");
    mockApi({ ...base, "/api/games": MTG });
    renderPage(<GameProvider><App /></GameProvider>, "/decks");
    expect(await screen.findByRole("link", { name: "Deck cards" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Decks" })).toBeInTheDocument();
  });
  it("Decks shows a coming-soon page, not the deck builder", async () => {
    localStorage.setItem("moc.game", "mtg");
    mockApi({ ...base, "/api/games": MTG });
    renderPage(<GameProvider><App /></GameProvider>, "/decks");
    expect(await screen.findByRole("heading", { name: /decks are coming soon/i })).toBeInTheDocument();
  });
});
