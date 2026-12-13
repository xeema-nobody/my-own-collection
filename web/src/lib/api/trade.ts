// trade API (Step 20C): types and calls of this domain; composed into `api` by ../api.ts.
import { qs, req } from "./http";
import type { CollectionExit } from "./types";

/** Step 19 Trade: derived from stacks, exit cost snapshots and bundle purchase records (cents, EUR rows only; other currencies apart). */
export type TradeReport = { since: string | null; until: string | null; spent: number; received: number; net_cash: number; realised: number | null;
  owned_at_cost: number; unrecovered: number; exits_cost: number; received_linked: number; received_unlinked: number; opened_cost: number; free_count: number; no_cost_count: number;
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

/** Step 23 investment ledger: one line per opening / bundle / bought item (cents, EUR in totals). */
export type LedgerCopies = { total: number; held_own: number; held_selling: number; held_deck: number; held_mystery: number; sold: number; given: number; other: number };
export type LedgerLine = { line: "opening" | "bundle" | "item"; id: string; label: string; date: string | null; units: number; cost: number | null; currency: string;
  copies: LedgerCopies; held_value: number; unpriced: number; received: number; received_other: Record<string, number>; listed: number;
  recovered_pct: number | null; remaining: number | null; result: number | null; recovered: boolean; kind?: string; status?: string };
export type LedgerTotals = { lines: number; cost: number; cost_unknown: number; received: number; held_value: number; unpriced: number; result: number;
  not_recovered: number; currency_other: Record<string, number>; listed: number };
export type Ledger = { items: LedgerLine[]; total_lines: number; totals: LedgerTotals };
export type LedgerParams = { kind?: string; status?: string; since?: string; until?: string; q?: string; limit?: number; offset?: number };
export type LedgerHeld = { source: "collection" | "deck" | "mystery"; stack_id: string; card_id: string; name: string; ownership: "own" | "selling"; quantity: number; value: number | null };
export type LedgerSold = { exit_id: string; card_id: string; name: string; date: string | null; quantity: number; net: number | null; currency: string; platform: string | null };
export type LedgerGiven = { exit_id: string; card_id: string; name: string; date: string | null; quantity: number; reason: string };
export type LedgerDetail = LedgerLine & { held: LedgerHeld[]; sold: LedgerSold[]; given: LedgerGiven[] };
/** Portfolio now: every copy in exactly one group. */
export type PortfolioGroup = { key: "own" | "selling" | "decks" | "sealed" | "slabs" | "others"; copies: number; value: number; cost: number; cost_missing: number; unpriced: number };
export type Portfolio = { groups: PortfolioGroup[]; total: Omit<PortfolioGroup, "key">;
  by_origin: { opening: number; bundle: number; item: number; unlinked: number; unpriced: { opening: number; bundle: number; item: number; unlinked: number } } };

export const tradeApi = {
  salesReport: () => req<SalesReport>("/api/collection/sales/report"),
  tradeReport: (since?: string, until?: string) => req<TradeReport>(`/api/trade/report${qs({ since, until })}`),
  tradePurchases: (p: TradePurchaseParams) => req<TradePurchases>(`/api/trade/purchases${qs(p)}`),
  tradeSold: (p: TradeSoldParams) => req<TradeSold>(`/api/trade/sold${qs(p)}`),
  ledger: (p: LedgerParams) => req<Ledger>(`/api/trade/ledger${qs(p)}`),
  ledgerLine: (line: string, id: string) => req<LedgerDetail>(`/api/trade/ledger/${line}/${encodeURIComponent(id)}`),
  portfolio: () => req<Portfolio>("/api/trade/portfolio"),
};
