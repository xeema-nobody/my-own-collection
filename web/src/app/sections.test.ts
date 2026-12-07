import { describe, expect, it } from "vitest";
import { LEGACY_REDIRECTS, SECTIONS, activeTab, sectionOf, visibleSections } from "./sections";

describe("sections table", () => {
  it("has at most 5 sections and every tab belongs to its section", () => {
    expect(SECTIONS.length).toBeLessThanOrEqual(5);
    for (const s of SECTIONS) for (const c of s.children ?? []) expect(sectionOf(c.path)?.id).toBe(s.id);
  });
  it("finds the section and tab of a path", () => {
    expect(sectionOf("/")?.id).toBe("overview");
    expect(sectionOf("/cards/pokemon:x-1")?.id).toBe("catalog");
    expect(sectionOf("/decks/abc")?.id).toBe("decks");
    expect(sectionOf("/alerts")).toBeUndefined();
    const decks = SECTIONS.find((s) => s.id === "decks")!;
    expect(activeTab(decks, "/decks/cards")?.label).toBe("Deck cards");
    expect(activeTab(decks, "/decks/abc")?.label).toBe("My decks");
  });
  it("hides Decks without deck cards", () => {
    expect(visibleSections({ decks: false, deckCards: false }).map((s) => s.id)).not.toContain("decks");
    expect(visibleSections({ decks: true, deckCards: true }).map((s) => s.id)).toContain("decks");
  });
  it("every legacy redirect goes to a path inside a section", () => {
    for (const [from, to] of LEGACY_REDIRECTS) { expect(from).not.toBe(to); expect(sectionOf(to)).toBeTruthy(); }
  });
});
