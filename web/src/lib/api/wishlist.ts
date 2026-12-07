// wishlist API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";
import type { BulkRemoveResult } from "./types";

export type WishEntry = {
  id: string; card_id: string; variant: string | null; grading: { company: string; grade: number; cert_number?: string | null; report_url?: string | null } | null;
  target_price: number | null; note: string | null; alert: boolean; created_at: string;
  card: { _id: string; name: string; number: string; rarity?: string; set?: { name: string }; images?: { small?: string } } | null;
  value: number | null; estimated: boolean; price_kind: string | null; source: string | null; thin: boolean; stale: boolean;
  needs_price: boolean; gap: number | null; hit: boolean;
};
export type WishIn = {
  card_id: string; variant?: string | null; grading?: { company: string; grade: number } | null;
  target_price?: number | null; note?: string | null; alert?: boolean;
};
export type WishPrices = { cards: number; fresh: number; stale: number; never: number; fresh_days: number };

export const wishlistApi = {
  wishlist: (cardId?: string) => req<WishEntry[]>("/api/wishlist" + qs({ card_id: cardId })),
  wishlistPrices: () => req<WishPrices>("/api/wishlist/prices"),
  addWish: (b: WishIn) => req<WishEntry>("/api/wishlist", post(b)),
  patchWish: (id: string, b: { target_price?: number | null; note?: string | null; alert?: boolean }) =>
    req<WishEntry>(`/api/wishlist/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  bulkRemoveWishes: (ids: string[]) => req<BulkRemoveResult>("/api/wishlist/bulk-remove", post({ ids })),
  removeWish: (id: string) => req<void>(`/api/wishlist/${id}`, { method: "DELETE" }),
};
