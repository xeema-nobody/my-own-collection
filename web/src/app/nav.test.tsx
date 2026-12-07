import { describe, expect, it, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { useLocation } from "react-router-dom";
import { mockApi, renderPage } from "../test/utils";
import App from "../App";
import { GameProvider } from "../lib/game";
import { LEGACY_REDIRECTS, SECTIONS } from "./sections";

const GAMES = { default: "pokemon", games: [{ id: "pokemon", label: "Pokémon", decks: true, deck_cards: true }] };
const api = () => mockApi({ "/api/games": GAMES, "/api/alerts/unread-count": { count: 3 }, "/api/admin/fetcher-status": { up: false } });

function Where() { const l = useLocation(); return <div data-testid="where">{l.pathname}{l.search}{l.hash}</div>; }
const open = (route: string) => renderPage(<GameProvider><App /><Where /></GameProvider>, route);

beforeEach(() => { localStorage.clear(); api(); });

describe("legacy URLs redirect to their new place, keeping query and hash", () => {
  for (const [from, to] of LEGACY_REDIRECTS) {
    it(`${from} -> ${to}`, async () => {
      open(`${from}?a=1&b=x#h`);
      await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(`${to}?a=1&b=x#h`));
    });
  }
  it("/collection?kind=sealed still lands on Sealed with its filters", async () => {
    open("/collection?kind=sealed&place=abc");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/collection/sealed?place=abc"));
  });
});

describe("navigation", () => {
  it("shows the sections, the bell and the search box", async () => {
    open("/collection/singles");
    for (const s of SECTIONS) expect(await screen.findByRole("link", { name: s.label })).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Alerts, 3 unread" })).toBeInTheDocument();
    expect(screen.getByRole("searchbox", { name: "Search the catalog" })).toBeInTheDocument();
  });
  it("shows the tabs of the active section and marks the active one", async () => {
    open("/collection/wishlist");
    expect(await screen.findByRole("link", { name: "Wishlist" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("link", { name: "Places" })).not.toHaveAttribute("aria-current");
  });
  it("every tab path of the table renders a page (not Page not found)", async () => {
    for (const s of SECTIONS) for (const c of s.children ?? []) {
      const { unmount } = open(c.path);
      await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(c.path));
      expect(screen.queryByText("Page not found")).not.toBeInTheDocument();
      unmount();
    }
  });
  it("the header search goes to /catalog?q=", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    open("/collection/singles");
    await userEvent.type(await screen.findByRole("searchbox", { name: "Search the catalog" }), "pikachu{enter}");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/catalog?q=pikachu"));
  });
});

describe("Settings > Data moved sections", () => {
  for (const [hash, to] of [["#sales", "/trade/sold"], ["#exits", "/trade/sold"], ["#publish-queue", "/trade/queue"]]) {
    it(`/settings?tab=data${hash} -> ${to}`, async () => {
      open(`/settings?tab=data${hash}`);
      await waitFor(() => expect(screen.getByTestId("where").textContent).toBe(to));
    });
  }
  it("/settings?tab=data without a hash stays in Settings", async () => {
    open("/settings?tab=data");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/settings?tab=data"));
  });
});
