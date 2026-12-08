// publish API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { BASE, getApiGame, post, qs, req } from "./http";
import type { Platform, StackSale } from "./types";

export type PackStrategy = "market" | "under" | "floor";
export type PackItem = { item_id: string; card_id: string; title: string; description: string; price: number | null; currency: string;
  quantity: number; photos: string[]; warnings: string[]; sale?: StackSale | null;
  /** Vinted rows are one copy (`item_id` = `<stack>#<copy>`); the Cardmarket stock sheet is one row per stack (`copy` null). */
  stack_id?: string; copy?: number | null;
  slab: boolean; vinted_condition: VintedCondition; vinted_parcel: VintedParcel; vinted_url: string | null;
  market_price?: number | null; queued?: boolean; stored?: { title: string; description: string; condition: VintedCondition; parcel: VintedParcel; price: number } | null };
export type VintedCondition = "New with tags" | "New without tags" | "Very good" | "Good" | "Satisfactory";
export type VintedParcel = "small" | "medium" | "large";
export type PublishState = "confirmed" | "publishing" | "published" | "failed" | "cancelled" | "removed";
export type PublishRow = { item_id: string; title: string; description: string; price: number; currency: string; condition: VintedCondition; parcel: VintedParcel;
  /** With a stored Vinted link: delete the old item and publish anew (Step 21) instead of updating it. */ republish?: boolean };
export type PublishEntry = { id: string; item_id: string; stack_id?: string | null; copy?: number | null; state: PublishState; mode: "create" | "update" | "republish"; republished_from?: string | null; url: string | null; error: string | null;
  photos: number; payload: PublishRow; updated_at: string };
export type PublishConfirmResult = { queued: number; failed: number; results: { item_id: string; ok: boolean; id?: string; error?: string }[] };
export type ListingPack = { platform: string; strategy: PackStrategy; pct: number; items: PackItem[]; missing: string[] };

export type RepriceRow = {
  item_id: string; copy: number; card_id: string; name: string | null; set: string | null; number: string | null; grade_key: string; quantity: number;
  platform: Platform; url: string | null; currency: string; asking_price: number | null; market: number | null;
  change_pct: number | null; change_amount: number | null; suggested: number | null;
  /** PriceCharting per copy (the suggestion's base), its gap to the asking price, and the average of the newest sold comps, base currency cents. */
  /** When the price behind Market was last fetched (UTC ISO text, or the observation day), like the Singles Fetched column. */
  fetched?: string | null;
  pricecharting?: { value: number; estimated: boolean } | null; pc_change_pct?: number | null; sold_avg?: { avg: number; n: number } | null; needs_platform_update: boolean; warnings: string[];
  last_sold: { price: number; currency: string | null; price_base: number | null; source: string | null; sold_at: string | null; condition_unknown: boolean } | null };
export type RepriceTable = { markup_pct: number; threshold_pct: number; rows: RepriceRow[] };

export const publishApi = {
  listingPack: (b: { ids: string[]; platform: "vinted" | "cardmarket"; strategy: PackStrategy; pct: number }) =>
    req<ListingPack>("/api/collection/listing-pack", post(b)),
  listingPackCsvUrl: (ids: string[], strategy: PackStrategy, pct: number) =>
    `${BASE}/api/collection/listing-pack.csv${qs({ ids: ids.join(","), strategy, pct, game: getApiGame() })}`,
  publishConfirm: (items: PublishRow[]) => req<PublishConfirmResult>("/api/publish/confirm", post({ items })),
  publishQueue: (states?: PublishState[], itemId?: string) => req<PublishEntry[]>(`/api/publish/queue${qs({ state: states, item_id: itemId })}`),
  publishRemoveVinted: (itemId: string) => req<{ item_id: string; removed_entries: number; dropped_listings: number }>(`/api/publish/stack/${encodeURIComponent(itemId)}/remove`, { method: "POST" }),
  publishMarkPublished: (id: string, url: string) => req<PublishEntry>(`/api/publish/queue/${id}/result`, post({ state: "published", url })),
  publishAct: (id: string, act: "cancel" | "retry" | "release") => req<PublishEntry>(`/api/publish/queue/${id}/${act}`, { method: "POST" }),
  reprice: () => req<RepriceTable>("/api/reprice"),
  repriceConfirm: (b: { item_id: string; platform: Platform; asking_price: number; copy?: number }) => req<{ id: string }>("/api/reprice/confirm", post(b)),
  repriceEvaluate: () => req<{ price_moves: number; sold_comps: number }>("/api/reprice/evaluate", post({})),
};
