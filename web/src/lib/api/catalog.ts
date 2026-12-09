// catalog API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";
import type { FetchLog } from "./types";

export type GameInfo = { id: string; label: string; decks: boolean; deck_cards?: boolean; deck_kind?: "pokemon" | "commander" };
export type PlannedGame = { id: string; label: string };
export type GamesResponse = { default: string; games: GameInfo[]; planned?: PlannedGame[] };
export type AvailableSet = { id: string; name: string; series: string | null; release_date: string | null; total: number | null; code: string | null; imported: number };

/** Bulk refresh selections: all owned / never fetched / stale > N days / most valuable first / one stack. */
export type FetchMode = "all" | "never" | "stale" | "valuable" | "stack";
/** Which cards a bulk run covers; "both" = collection first, then wishlist-only cards. */
export type FetchScope = "collection" | "wishlist" | "both";

export const catalogApi = {
  games: () => req<GamesResponse>("/api/games"),
  cards: (p: Record<string, unknown>) => req<any>("/api/cards" + qs(p)),
  card: (id: string, variant?: string) => req<any>(`/api/cards/${encodeURIComponent(id)}` + qs({ variant })),
  priceHistory: (id: string, p: { source?: string[]; kind?: string; grade_key?: string; days?: number; variant?: string } = {}) =>
    req<any[]>(`/api/cards/${encodeURIComponent(id)}/prices` + qs(p)),
  priceMatrix: (id: string, variant?: string) => req<any>(`/api/cards/${encodeURIComponent(id)}/price-matrix` + qs({ variant })),
  priceSources: () => req<any[]>("/api/admin/price-sources"),
  cardCompare: (id: string, p: { company?: string; grade?: number; variant?: string } = {}) =>
    req<any>(`/api/cards/${encodeURIComponent(id)}/compare` + qs(p)),
  findVariants: (id: string) => req<{ variants: string[]; found: Record<string, string> }>(`/api/cards/${encodeURIComponent(id)}/find-variants`, { method: "POST" }),
  cardMatches: (id: string) => req<any>(`/api/cards/${encodeURIComponent(id)}/match`),
  confirmMatch: (id: string, source: string, url: string) =>
    req<any>(`/api/cards/${encodeURIComponent(id)}/match/${source}`, post({ url })),
  clearMatch: (id: string, source: string) =>
    req<void>(`/api/cards/${encodeURIComponent(id)}/match/${source}`, { method: "DELETE" }),
  fetchStatus: (id: string, variant?: string) => req<Record<string, FetchLog | null>>(`/api/cards/${encodeURIComponent(id)}/fetch-status` + qs({ variant })),
  sets: (withStats = false, language?: string) => req<any[]>("/api/sets" + qs({ with_stats: withStats || undefined, language })),
  filters: () => req<any>("/api/filters"),
  importCatalog: (sets?: string[], tcg?: string) => req<any>("/api/admin/catalog/import" + qs({ sets, tcg }), { method: "POST" }),
  availableSets: (tcg: string) => req<AvailableSet[]>("/api/admin/catalog/available-sets" + qs({ tcg })),
  jaSets: () => req<{ id: string; name: string; total: number | null; printed_total: number | null; imported: number }[]>("/api/admin/catalog/ja/sets"),
  importJaSets: (sets: string[]) => req<any>("/api/admin/catalog/ja/import" + qs({ sets }), { method: "POST" }),
  catalogImagesStatus: () => req<{ legacy: number; restorable: number; top_sets: { set: string; cards: number }[] }>("/api/admin/catalog/images/status"),
  repointCatalogImages: () => req<any>("/api/admin/catalog/images/repoint", { method: "POST" }),
  restoreCatalogImages: () => req<{ restored: number }>("/api/admin/catalog/images/restore", { method: "POST" }),
  catalogEnrichStatus: () => req<{ missing: { deck: number; collection: number; all: number }; last: { status: string; stats: any } | null }>("/api/admin/catalog/enrich"),
  runCatalogEnrich: (scope: "deck" | "collection" | "all") => req<{ started: boolean }>("/api/admin/catalog/enrich" + qs({ scope }), { method: "POST" }),
  catalogAudit: (tcg?: string) => req<any>("/api/admin/catalog/audit" + qs({ tcg })),
  retryIncompleteImports: (tcg?: string) => req<{ started: boolean; sets: string[] }>("/api/admin/catalog/import/retry-incomplete" + qs({ tcg }), { method: "POST" }),
  refreshCardPrice: (id: string) => req<{ found: boolean; prices: number; tracked: boolean }>(`/api/cards/${encodeURIComponent(id)}/refresh-price`, { method: "POST" }),
  refreshPrices: (scope = "tracked", sets?: string[], tcg?: string) =>
    req<any>("/api/admin/prices/refresh" + qs({ scope, sets, tcg }), { method: "POST" }),
  fetchPrices: (b: { cards?: string[]; sets?: string[]; owned?: boolean; missing?: boolean; wishlist?: boolean; sources?: string[]; force?: boolean;
    mode?: FetchMode; stale_days?: number; stack_id?: string; scope?: FetchScope }) =>
    req<{ started: boolean; cards: number }>("/api/admin/prices/fetch", post(b)),
  fetchControl: (action: "pause" | "resume" | "cancel") =>
    req<{ ok: boolean }>("/api/admin/prices/fetch/control", post({ action })),
  fetchRetry: () => req<{ started: boolean; cards: number }>("/api/admin/prices/fetch/retry", { method: "POST" }),
  fetchCardPrices: (id: string, b: { sources?: string[]; force?: boolean; variant?: string } = {}) =>
    req<{ started: boolean; cards: number }>(`/api/cards/${encodeURIComponent(id)}/fetch-prices`, post(b)),
};
