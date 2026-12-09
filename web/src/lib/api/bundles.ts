// bundles API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { post, qs, req } from "./http";
import type { Platform } from "./types";

/** Step 18 bundles: money in cents, the shares come from the server (the client does no money maths). */
export type WeightSource = "listing" | "value" | "manual" | "missing";
export type BundleItemIn = { id: string; quantity?: number; copy?: number; copies?: number[]; weight?: number };
/** What the server says about one copy of a stack (published?, where, asking price in base cents, photos). */
export type AvailableCopy = { copy: number; published: boolean; platforms: string[]; ask: number | null; photos: number };
export type BundleSaleBody = { items: BundleItemIn[]; total: number; fees?: number | null; shipping_paid?: number | null; platform?: Platform | null;
  currency?: string; date?: string | null; note?: string | null };
/** A card bought in a bundle that is not in the collection yet (Step 22): raw single, `weight` = reference cents per copy. */
export type BundleNewItemIn = { key?: string; card_id: string; variant?: string | null; language?: string; condition?: string; quantity?: number; weight?: number };
/** `total` (cents) or `percent` (of the reference total), exactly one; `ownership` is the side of the NEW stacks (default own). */
export type BundlePurchaseBody = { items?: BundleItemIn[]; new_items?: BundleNewItemIn[]; total?: number; percent?: number; ownership?: "own" | "selling";
  currency?: string; date?: string | null; source?: string | null; note?: string | null };
export type BundleError = { id: string; name: string | null; code: number; msg: string };
export type BundlePreviewItem = { id: string; card_id?: string; name: string | null; quantity: number; stack_quantity?: number; image?: string | null;
  weight: number | null; weight_source: WeightSource; weight_total?: number; share?: number; per_copy?: number; fees?: number | null; shipping_paid?: number | null;
  realised?: number | null; net?: number | null; copies?: number[]; available_copies?: AvailableCopy[]; ambiguous?: boolean; published_on?: string[];
  closes?: { copy: number; platforms: string[]; photos: number }[]; rounding?: number;
  new?: boolean; key?: string; variant?: string | null; language?: string; condition?: string; ownership?: "own" | "selling";
  joins?: { stack_id: string; quantity: number } | null; market?: number | null; market_total?: number | null; market_pct?: number | null; replaces?: number | null; replaces_currency?: string | null; delist?: string[]; errors: { code: number; msg: string }[] };
export type BundlePreview = { kind: "sale" | "purchase"; items: BundlePreviewItem[]; total: number; currency: string; date: string;
  reference_total: number | null; adjustment: number | null; adjustment_pct: number | null; equal_split?: boolean; realised?: number | null; net?: number; fees_total?: number; shipping_total?: number;
  rounding?: number | null; replaces?: number; delist?: string[]; errors: BundleError[]; ok: boolean;
  percent?: number | null; ownership?: "own" | "selling"; new_count?: number; joins_count?: number };
export type BundleMember = { stack_id: string; card_id: string; name: string; quantity: number; copies?: number[]; weight: number | null; weight_source: WeightSource; share: number;
  per_copy: number; fees?: number | null; shipping_paid?: number | null; exit_id?: string | null; replaced?: number | null;
  created?: boolean; merged?: boolean; ownership?: "own" | "selling"; conflict?: boolean };
export type BundleRecord = { id: string; kind: "sale" | "purchase"; status: "ok" | "partial"; total: number; currency: string; date: string; reference_total: number | null;
  adjustment: number | null; platform?: Platform | null; fees?: number | null; shipping_paid?: number | null; source?: string | null; note?: string | null;
  ownership?: "own" | "selling"; members: BundleMember[]; created_at: string; realised?: number | null; delist?: string[]; net?: number;
  closed?: { name: string; copies: number[]; platforms: string[] }[] };

export const bundlesApi = {
  bundleSalePreview: (b: BundleSaleBody) => req<BundlePreview>("/api/collection/bundles/sale/preview", post(b)),
  bundleSale: (b: BundleSaleBody) => req<BundleRecord>("/api/collection/bundles/sale", post(b)),
  bundlePurchasePreview: (b: BundlePurchaseBody) => req<BundlePreview>("/api/collection/bundles/purchase/preview", post(b)),
  bundlePurchase: (b: BundlePurchaseBody) => req<BundleRecord>("/api/collection/bundles/purchase", post(b)),
  bundles: (kind?: "sale" | "purchase") => req<BundleRecord[]>(`/api/collection/bundles${qs({ kind })}`),
};
