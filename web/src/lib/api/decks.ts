// decks API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";
import type { CollectionTotals, DeckPower, FacetValue, Photo, PhotoKind } from "./types";

export type DeckPool = { stacks: number; cards: number; value: number; unpriced: number };
export type DeckBulkItem = { card_id: string; variant: string | null; language: string; quantity: number; ownership?: "own" | "selling"; place_id?: string | null };
export type DeckCardsPage = { total: number; items: any[]; totals?: CollectionTotals; pool: DeckPool };
export type DeckLevel = "beginner" | "intermediate" | "advanced";
export type DeckEstimate = { value: number | null; unpriced: number };
export type DeckHead = { id: string; name: string; level: DeckLevel; power: DeckPower; theme: string | null; notes: string | null;
  energy: Record<string, number>; allow_missing: boolean; random_eligible: boolean; total: number; ready: boolean; verdict: string; estimate: DeckEstimate; has_own?: boolean; updated_at: string };
export type DeckEntryOut = { stack_id: string; card_id: string; variant: string | null; quantity: number; max: number; stack_quantity: number; name: string;
  supertype: string | null; subtypes: string[]; value: number | null; unit: number | null; image: string | null; set: string | null; number: string | null };
export type ListingKind = "single" | "bundle" | "mystery";
export type ListingState = "draft" | "queued" | "listed" | "sold";
export type DeckListing = { id: string; kind: ListingKind; deck_ids: string[]; decks: { id: string; name: string | null }[]; level: DeckLevel | null; discount_pct: number;
  title: string; description: string; price: number; currency: string; category: string; parcel: "small" | "medium" | "large"; condition: string;
  state: ListingState; url: string | null; photos: number; suggestion?: Record<string, unknown> };
export type DeckSaleSettings = { factor: number; floor_beginner: number; floor_intermediate: number; floor_advanced: number };
export type DeckExit = { id: string; listing_id: string; kind: ListingKind; title: string; price: number; fees: number | null; shipping_paid: number | null; realised: number;
  date: string; platform: string; decks: { name: string; level: DeckLevel; value: number | null; cards: { name: string; quantity: number }[] }[] };
export type DeckFull = DeckHead & { cards: DeckEntryOut[] };
export type DeckMsg = { code: string; text: string; [k: string]: unknown };
export type DeckReport = { counts: Record<string, number>; errors: DeckMsg[]; warnings: DeckMsg[]; info: DeckMsg[]; weak: { name: string; why: string }[];
  suggestions: { card_id: string; name: string; free: number; why: string }[]; suggested_level: DeckLevel; suggested_power: DeckPower;
  ready: boolean; verdict: string; estimate: DeckEstimate; playtest?: PlaytestStats | null };
export type ProposalCard = { stack_id: string; card_id: string; name: string; supertype: string | null; quantity: number; value: number | null;
  image: string | null; set: string | null; number: string | null };
export type DeckProposal = { name: string; level: DeckLevel; power: DeckPower; theme: string | null; energy: Record<string, number>; total: number; ready: boolean;
  verdict: string; errors: DeckMsg[]; warnings: DeckMsg[]; weak: { name: string; why: string }[]; playtest: PlaytestStats | null;
  suggested_level: DeckLevel; suggested_power: DeckPower; estimate: DeckEstimate; cards: ProposalCard[];
  archetype?: "evolution" | "beatdown" | "balanced" | "dual" | null; why?: string[]; left_out?: { name: string; reason: string }[] };
export type ProposalClash = { stack_id: string; name: string; free: number; wanted: Record<string, number> };
export type ProposalHint = { kind?: "pokemon" | "trainer"; role?: string; name: string; needs: string; copies: number; type: string | null; card_id: string | null };
export type ProposalsOut = { candidates: DeckProposal[]; clashes: ProposalClash[]; notes: string[]; hints?: ProposalHint[]; energy_images?: Record<string, string | null> };
export type PlaytestStats = { n: number; seed: number; p_basic_opening: number; mean_mulligans: number; p_energy_turn2: number; p_basic_and_energy_opening: number };
export type PlaytestCard = { slot: number; name: string; kind: "basic" | "pokemon" | "trainer" | "energy"; image: string | null };
export type PlaytestState = { seed: number | null; turn: number; mulligans: number; log: string[]; deck_out?: boolean;
  zones: { hand: number[]; deck: number[]; discard: number[]; prizes: number[] } };
export type PlaytestAction = "next_turn" | "draw" | "discard" | "take_prize";
export const ENERGY_TYPES = ["Grass", "Fire", "Water", "Lightning", "Psychic", "Fighting", "Darkness", "Metal", "Fairy", "Dragon"] as const;
export type DeckCardsFacets = { sets: FacetValue[]; rarities: FacetValue[]; types: FacetValue[]; languages: FacetValue[]; supertypes: string[] };

const candBody = (p: DeckProposal) => ({ name: p.name, level: p.level, power: p.power, theme: p.theme, energy: p.energy,
  cards: p.cards.map((c) => ({ stack_id: c.stack_id, quantity: c.quantity })) });

export const decksApi = {
  deckCards: (p: Record<string, unknown>) => req<DeckCardsPage>("/api/deck-cards" + qs(p)),
  deckCardsFacets: (ownership?: string) => req<DeckCardsFacets>("/api/deck-cards/facets" + qs({ ownership })),
  deckCardsCalculatePrices: (onlyMissing = true) => req<{ started: boolean }>("/api/deck-cards/prices" + qs({ only_missing: onlyMissing }), { method: "POST" }),
  deckCardsBulkAdd: (items: DeckBulkItem[]) => req<{ added_cards: number; added_copies: number; stacks: number }>("/api/deck-cards/bulk-add", post({ items })),
  deckCardsSetCounts: (set: string) => req<Record<string, number>>("/api/deck-cards/set-counts" + qs({ set })),
  decks: () => req<DeckHead[]>("/api/decks"),
  deck: (id: string) => req<DeckFull>(`/api/decks/${id}`),
  deckCreate: (b: { name: string; level?: DeckLevel; power?: DeckPower; theme?: string }) => req<DeckFull>("/api/decks", post(b)),
  deckPatch: (id: string, b: Partial<Pick<DeckHead, "name" | "level" | "power" | "theme" | "notes" | "allow_missing" | "energy" | "random_eligible">>) =>
    req<DeckFull>(`/api/decks/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deckDissolve: (id: string) => req<{ deleted: boolean }>(`/api/decks/${id}`, { method: "DELETE" }),
  deckSetCards: (id: string, cards: { stack_id: string; quantity: number }[]) =>
    req<DeckFull>(`/api/decks/${id}/cards`, { method: "PUT", body: JSON.stringify({ cards }) }),
  deckPropose: (b: { theme?: string; level: DeckLevel; power: DeckPower; count: number; seed?: number; special_energy?: boolean }) => req<ProposalsOut>("/api/decks/proposals", post(b)),
  deckProposalAccept: (p: DeckProposal) => req<DeckFull>("/api/decks/proposals/accept", post(candBody(p))),
  candPlaytestStart: (c: DeckProposal, seed?: number) => req<{ state: PlaytestState; cards: PlaytestCard[] }>("/api/decks/proposals/playtest/start", post({ candidate: candBody(c), seed })),
  candPlaytestAct: (c: DeckProposal, state: PlaytestState, action: PlaytestAction, slot?: number) =>
    req<{ state: PlaytestState }>("/api/decks/proposals/playtest/act", post({ candidate: candBody(c), state, action, slot })),
  candPlaytestStats: (c: DeckProposal, n: number) => req<PlaytestStats>("/api/decks/proposals/playtest/stats", post({ candidate: candBody(c), n })),
  deckListings: () => req<DeckListing[]>("/api/deck-listings"),
  deckListingCreate: (b: { kind: ListingKind; deck_ids: string[]; level?: DeckLevel; discount_pct?: number }) => req<DeckListing>("/api/deck-listings", post(b)),
  deckListingPatch: (id: string, b: Partial<Pick<DeckListing, "title" | "description" | "price" | "discount_pct" | "category" | "parcel" | "condition" | "url">>) =>
    req<DeckListing>(`/api/deck-listings/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deckListingRedraft: (id: string) => req<DeckListing>(`/api/deck-listings/${id}/redraft`, { method: "POST" }),
  deckListingDelete: (id: string) => req<{ deleted: boolean }>(`/api/deck-listings/${id}`, { method: "DELETE" }),
  deckListingQueue: (id: string, republish = false) => req<{ id: string; mode: string }>(`/api/deck-listings/${id}/queue${republish ? "?republish=true" : ""}`, { method: "POST" }),
  deckListingSell: (id: string, b: { price: number; fees?: number; shipping_paid?: number; deck_id?: string }) =>
    req<{ sold: boolean; decks: string[]; realised: number; cards_consumed: number }>(`/api/deck-listings/${id}/sell`, post(b)),
  deckExits: () => req<DeckExit[]>("/api/deck-listings/exits"),
  deckSaleSettings: () => req<DeckSaleSettings>("/api/deck-listings/settings"),
  deckSaleSettingsPut: (b: DeckSaleSettings) => req<DeckSaleSettings>("/api/deck-listings/settings", { method: "PUT", body: JSON.stringify(b) }),
  listingPhotos: (id: string) => req<Photo[]>(`/api/deck-listings/${id}/photos`),
  uploadListingPhoto: (id: string, photo: Blob, kind: PhotoKind = "other") =>
    req<Photo>(`/api/deck-listings/${id}/photos` + qs({ kind }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  deckReport: (id: string) => req<DeckReport>(`/api/decks/${id}/report`),
  playtestStart: (id: string, seed?: number) => req<{ state: PlaytestState; cards: PlaytestCard[] }>(`/api/decks/${id}/playtest/start`, post(seed == null ? {} : { seed })),
  playtestAct: (id: string, state: PlaytestState, action: PlaytestAction, slot?: number) =>
    req<{ state: PlaytestState }>(`/api/decks/${id}/playtest/act`, post({ state, action, slot })),
  playtestStats: (id: string, n: number) => req<PlaytestStats>(`/api/decks/${id}/playtest/stats` + qs({ n })),
  deckPrices: (id: string) => req<{ started: boolean; cards: number }>(`/api/decks/${id}/prices`, { method: "POST" }),
  deckCardsSummary: (ownership?: string) => req<DeckPool>("/api/deck-cards/summary" + qs({ ownership })),
  deckCardPatch: (id: string, b: { quantity?: number; notes?: string }) => req<any>(`/api/deck-cards/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deckCardRemove: (id: string, quantity?: number) => req<{ deleted: boolean; quantity: number; removed: number }>(`/api/deck-cards/${id}` + qs({ quantity }), { method: "DELETE" }),
  deckCardToCollection: (id: string, quantity: number, condition: string) => req<{ moved: number; deck_left: number }>(`/api/deck-cards/${id}/move-to-collection`, post({ quantity, condition })),
  collectionToDeck: (id: string, quantity: number) => req<{ moved: number; collection_left: number }>(`/api/collection/${id}/move-to-deck`, post({ quantity })),
};
