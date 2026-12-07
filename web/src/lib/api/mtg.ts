// mtg API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";
import type { DeckPower } from "./types";

// --- MTG Commander decks (Step 9d, docs/mtg-deck-rules.md) ---
export type MtgMsg = { code: string; text: string; [k: string]: unknown };
export type MtgCard = { stack_id: string | null; card_id: string | null; name: string; quantity: number; commander: boolean; image: string | null; set: string | null;
  number: string | null; unit: number | null; value: number | null; cmc: number | null; mana_cost: string | null; color_identity: string[]; ownership?: string;
  virtual?: boolean; role: string | null; kind: string | null; land: number; type: string; max?: number | null; source?: "deck" | "collection" };
export type MtgReport = { counts: { total: number; commanders: number; lands: number; basic: number; nonbasic_lands: number; utility_lands: number; virtual: number };
  commanders: string[]; identity: string[]; errors: MtgMsg[]; warnings: MtgMsg[]; info: MtgMsg[]; roles: Record<string, number>;
  targets: { role: string; have: number; target: number; min?: number }[]; curve: number[]; pips: Record<string, number>; power: DeckPower;
  ready: boolean; verdict: string; estimate?: { value: number | null; unpriced: number } };
export type MtgDeckHead = { id: string; name: string; power: DeckPower; theme: string | null; notes: string | null;
  commanders: { stack_id: string; name: string; image: string | null }[]; identity: string[]; basic_fill: Record<string, number>; total: number; ready: boolean;
  verdict: string; estimate: { value: number | null; unpriced: number }; updated_at: string };
export type MtgDeck = MtgDeckHead & { cards: MtgCard[]; report: MtgReport };
export type MtgPick = { stack_id: string; card_id: string; name: string; image: string | null; identity: string[]; free: number; set: string | null;
  number: string | null; unit: number | null; cmc: number | null; role: string | null; kind: string | null; type: string; in_deck?: boolean; source?: "deck" | "collection" };
export type MtgPool = { identity: string[]; total: number; items: MtgPick[] };
export type MtgHint = { card_id: string; name: string; image: string | null; variant: string | null; role: string; why: string };
export type MtgCandidate = { name: string; power: DeckPower; theme: string | null; tribes: string[]; commanders: string[]; basic_fill: Record<string, number>; cards: MtgCard[];
  total: number; ready: boolean; verdict: string; errors: MtgMsg[]; warnings: MtgMsg[]; info: MtgMsg[]; counts: MtgReport["counts"]; roles: Record<string, number>;
  targets: MtgReport["targets"]; curve: number[]; pips: Record<string, number>; identity: string[]; estimate: { value: number | null; unpriced: number };
  why: string[]; left_out: { name: string; why: string }[]; shortfalls: { role: string; have: number; target: number; reason: string }[]; missing: number; hints: MtgHint[] };
export type MtgSetCards = { cards: { stack_id: string; quantity: number }[]; commanders: string[]; basic_fill: Record<string, number> };

export const mtgApi = {
  mtgDecks: () => req<MtgDeckHead[]>("/api/mtg-decks"),
  mtgDeck: (id: string) => req<MtgDeck>(`/api/mtg-decks/${id}`),
  mtgDeckCreate: (b: { name: string; power?: DeckPower }) => req<MtgDeck>("/api/mtg-decks", post(b)),
  mtgDeckPatch: (id: string, b: { name?: string; power?: DeckPower; notes?: string; basic_fill?: Record<string, number> }) =>
    req<MtgDeck>(`/api/mtg-decks/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  mtgDeckDissolve: (id: string) => req<{ deleted: boolean }>(`/api/mtg-decks/${id}`, { method: "DELETE" }),
  mtgDeckSetCards: (id: string, b: MtgSetCards) => req<MtgDeck>(`/api/mtg-decks/${id}/cards`, { method: "PUT", body: JSON.stringify(b) }),
  mtgDeckPool: (id: string, p: { q?: string; role?: string; singles?: boolean }) => req<MtgPool>(`/api/mtg-decks/${id}/pool` + qs(p)),
  mtgCommanders: (q?: string, singles?: boolean) => req<MtgPick[]>("/api/mtg-decks/commanders" + qs({ q, singles: singles ? true : undefined })),
  mtgPartners: (stack: string, q?: string, singles?: boolean) => req<MtgPick[]>(`/api/mtg-decks/commanders/${stack}/partners` + qs({ q, singles: singles ? true : undefined })),
  mtgPropose: (b: { commanders: string[]; power: DeckPower; count: number; seed?: number; singles?: boolean }) => req<{ candidates: MtgCandidate[] }>("/api/mtg-decks/proposals", post(b)),
  mtgAccept: (c: MtgCandidate) => req<MtgDeck>("/api/mtg-decks/proposals/accept", post({ name: c.name, power: c.power, theme: c.theme, commanders: c.commanders, basic_fill: c.basic_fill,
    cards: c.cards.filter((e) => e.stack_id).map((e) => ({ stack_id: e.stack_id, quantity: e.quantity })) })),
};
