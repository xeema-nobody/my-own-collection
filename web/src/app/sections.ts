/** The one navigation table: primary sections, their secondary tabs, legacy redirects. The bar, the tabs, the redirects and the nav tests all read it. */
export type NavFlags = { decks: boolean; deckCards: boolean };
export type NavItem = { label: string; path: string; /** exact match only */ end?: boolean; visible?: (f: NavFlags) => boolean };
export type Section = {
  id: string; label: string; /** where the bar link goes */ path: string;
  /** every pathname under one of these prefixes belongs to the section */ prefixes: string[];
  end?: boolean; children?: NavItem[]; visible?: (f: NavFlags) => boolean;
};

export const SECTIONS: Section[] = [
  { id: "overview", label: "Overview", path: "/", prefixes: ["/"], end: true },
  { id: "collection", label: "Collection", path: "/collection/singles", prefixes: ["/collection"], children: [
    { label: "Singles", path: "/collection/singles" }, { label: "Slabs", path: "/collection/slabs" },
    { label: "Sealed", path: "/collection/sealed" }, { label: "Others", path: "/collection/others" },
    { label: "Wishlist", path: "/collection/wishlist" }, { label: "Places", path: "/collection/places" },
  ] },
  { id: "decks", label: "Decks", path: "/decks", prefixes: ["/decks"], visible: (f) => f.deckCards, children: [
    { label: "Deck cards", path: "/decks/cards" }, { label: "My decks", path: "/decks" },
  ] },
  { id: "trade", label: "Trade", path: "/trade", prefixes: ["/trade"], children: [
    { label: "Overview", path: "/trade", end: true }, { label: "Sold", path: "/trade/sold" }, { label: "Bought", path: "/trade/bought" },
    { label: "Listings", path: "/trade/listings" }, { label: "Vinted queue", path: "/trade/queue" },
  ] },
  { id: "catalog", label: "Catalog", path: "/catalog", prefixes: ["/catalog", "/cards"], children: [
    { label: "Search", path: "/catalog", end: true }, { label: "Sets", path: "/catalog/sets" },
  ] },
];

/** Old URL -> new URL. Query string and hash are kept by the redirect. */
export const LEGACY_REDIRECTS: [string, string][] = [
  ["/dashboard", "/"], ["/search", "/catalog"],
  ["/singles", "/collection/singles"], ["/slabs", "/collection/slabs"], ["/sealed", "/collection/sealed"], ["/others", "/collection/others"],
  ["/wishlist", "/collection/wishlist"], ["/places", "/collection/places"],
  ["/deck-cards", "/decks/cards"], ["/sets", "/catalog/sets"], ["/reprice", "/trade/listings"],
];

const under = (path: string, prefix: string) => prefix === "/" ? path === "/" : path === prefix || path.startsWith(prefix + "/");

export const visibleSections = (f: NavFlags) => SECTIONS.filter((s) => !s.visible || s.visible(f));
export const sectionOf = (path: string): Section | undefined =>
  SECTIONS.find((s) => s.prefixes.some((p) => under(path, p)));

/** The tab that is active: the longest matching path among the siblings. */
export function activeTab(section: Section, path: string): NavItem | undefined {
  const hits = (section.children ?? []).filter((c) => (c.end ? path === c.path : under(path, c.path)));
  return hits.sort((a, b) => b.path.length - a.path.length)[0];
}
