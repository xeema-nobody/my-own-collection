import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import PageHeader from "./PageHeader";
import { breadcrumbs } from "./sections";

const flags = { decks: true, deckCards: true };
const at = (url: string) => render(<MemoryRouter initialEntries={[url]}><PageHeader flags={flags} /></MemoryRouter>);

describe("breadcrumbs", () => {
  it("card page: Catalog > Search > Card, links up, no heading", () => {
    at("/cards/pokemon%3Abase1-4");
    const nav = screen.getByRole("navigation", { name: "Breadcrumb" });
    expect(nav).toHaveTextContent("Catalog›Search›Card");
    expect(screen.getByRole("link", { name: "Catalog" })).toHaveAttribute("href", "/catalog/sets".replace("/sets", ""));
    expect(screen.getByRole("link", { name: "Search" })).toHaveAttribute("href", "/catalog");
    expect(screen.queryByRole("heading")).toBeNull();
  });
  it("deck page: Decks > My decks > Deck", () => {
    at("/decks/abc");
    expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent("Decks›My decks›Deck");
  });
  it("nothing on list pages, Deck cards or the home page", () => {
    for (const p of ["/", "/catalog", "/decks", "/decks/cards", "/collection/singles", "/trade/sold"]) expect(breadcrumbs(p, flags)).toEqual([]);
  });
});
