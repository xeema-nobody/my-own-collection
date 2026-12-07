// trade API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { qs, req } from "./http";
import type { CollectionExit } from "./types";

/** Step 19 Trade: derived from stacks, exit cost snapshots and bundle purchase records (cents, EUR rows only; other currencies apart). */
export type TradeReport = { since: string | null; until: string | null; spent: number; received: number; net_cash: number; realised: number | null;
  owned_at_cost: number; unrecovered: number; exits_cost: number; free_count: number; no_cost_count: number;
  by_month: { month: string; spent: number; received: number }[]; by_kind: Record<string, number>; by_source: Record<string, number>;
  by_platform: Record<string, number>; currency_other: Record<string, number> };
export type TradePurchaseRow = { line?: "item"; id: string; card_id: string; name: string; number: string | null; set: string | null; kind: string; quantity: number;
  unit_price: number | null; total: number; currency: string; date: string | null; source: string | null; type: string | null; bundle_id: string | null;
  status: "owned" | "sold" | "gifted" | "removed"; exit_id: string | null };
export type TradePurchaseLine = TradePurchaseRow | { line: "bundle"; bundle_id: string; date: string | null; source: string | null; currency: string; total: number | null; quantity: number; members: TradePurchaseRow[] };
export type TradePurchases = { items: TradePurchaseLine[]; total_lines: number; totals: { spent: number; quantity: number; currency_other: Record<string, number> } };
export type TradePurchaseParams = { kind?: string; since?: string; until?: string; source?: string; type?: string; status?: string; q?: string; limit?: number; offset?: number };
export type SalesReport = { by_status: Record<string, { stacks: number; cards: number }>; listed_value: number;
  platforms: Record<string, { stacks: number; cards: number; value: number }>;
  sold: { sales: number; bundles?: number; cards: number; revenue: number; net?: number; fees: number; shipping: number; realised: number | null; realised_known: number; avg_days_to_sell: number | null } };
export type TradeSoldParams = { since?: string; until?: string; platform?: string; reason?: string; kind?: string; q?: string; limit?: number; offset?: number };
export type TradeSold = { items: CollectionExit[]; total_lines: number; totals: { cards: number; received: number; realised_known: number; currency_other: Record<string, number> } };

export const tradeApi = {
  salesReport: () => req<SalesReport>("/api/collection/sales/report"),
  tradeReport: (since?: string, until?: string) => req<TradeReport>(`/api/trade/report${qs({ since, until })}`),
  tradePurchases: (p: TradePurchaseParams) => req<TradePurchases>(`/api/trade/purchases${qs(p)}`),
  tradeSold: (p: TradeSoldParams) => req<TradeSold>(`/api/trade/sold${qs(p)}`),
};
