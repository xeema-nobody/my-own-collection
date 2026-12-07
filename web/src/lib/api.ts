// Single API client: all backend calls go through here.
// "" (set at build time for the phone page) = same origin; unset = the local API
const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8100";

/** Scraped/upstream urls end up in href: only http(s) may become a link (blocks javascript:). */
export const safeUrl = (u: string | null | undefined): string | undefined =>
  u && /^https?:\/\//i.test(u) ? u : undefined;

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
export type PublishRow = { item_id: string; title: string; description: string; price: number; currency: string; condition: VintedCondition; parcel: VintedParcel };
export type PublishEntry = { id: string; item_id: string; stack_id?: string | null; copy?: number | null; state: PublishState; mode: "create" | "update"; url: string | null; error: string | null;
  photos: number; payload: PublishRow; updated_at: string };
export type PublishConfirmResult = { queued: number; failed: number; results: { item_id: string; ok: boolean; id?: string; error?: string }[] };
export type ListingPack = { platform: string; strategy: PackStrategy; pct: number; items: PackItem[]; missing: string[] };

export type RepriceRow = {
  item_id: string; copy: number; card_id: string; name: string | null; set: string | null; number: string | null; grade_key: string; quantity: number;
  platform: Platform; url: string | null; currency: string; asking_price: number | null; market: number | null;
  change_pct: number | null; change_amount: number | null; suggested: number | null; needs_platform_update: boolean; warnings: string[];
  last_sold: { price: number; currency: string | null; price_base: number | null; source: string | null; sold_at: string | null; condition_unknown: boolean } | null };
export type RepriceTable = { markup_pct: number; threshold_pct: number; rows: RepriceRow[] };

// Game selector (Step 8f C): every request carries the active game. Set by GameProvider; "pokemon" until then.
let activeGame = "pokemon";
export const setApiGame = (g: string) => { activeGame = g; };
export const getApiGame = () => activeGame;
export type GameInfo = { id: string; label: string; decks: boolean; deck_cards?: boolean; deck_kind?: "pokemon" | "commander" };
export type PlannedGame = { id: string; label: string };
export type GamesResponse = { default: string; games: GameInfo[]; planned?: PlannedGame[] };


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

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(BASE + path, {
    ...init,
    headers: { "content-type": "application/json", "X-Moc-Game": activeGame, ...(init?.headers || {}) },
  });
  if (!r.ok) {
    const body = await r.json().catch(() => ({}));
    throw new ApiError(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? r.statusText), r.status);
  }
  return r.status === 204 ? (undefined as T) : r.json();
}
const qs = (p: Record<string, unknown>) => {
  const u = new URLSearchParams();
  Object.entries(p).forEach(([k, v]) => {
    if (Array.isArray(v)) v.forEach((x) => u.append(k, String(x)));
    else if (v !== undefined && v !== "" && v !== null) u.set(k, String(v));
  });
  const s = u.toString();
  return s ? "?" + s : "";
};
const post = (b: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(b) });

export type ExitReason = "sold" | "gifted" | "removed" | "opened";
export type PullIn = { card_id: string; condition?: string; language?: string; variant?: string | null; quantity: number };
export type PullOut = PullIn & { stack_id: string; type_conflict?: boolean };
export type OpenProductIn = { quantity: number; date?: string | null; note?: string | null; extras?: string | null; pulled?: PullIn[] };
export type OpenResult = { opening_id: string; opened: number; left: number; stack_deleted: boolean; pulled: PullOut[] };
export type OpeningRow = { id: string; card_id: string; name: string; date: string; units: number; cost: number | null; pulls_value: number | null;
  net: number | null; roi: number | null; kept_value: number | null; vs_kept: number | null; pulled_copies: number; priced_copies: number;
  unpriced: number; hits: number; hit_rate: number | null; best_hit: { card_id: string; name: string | null; value: number } | null };
export type OpeningProduct = { card_id: string; name: string | null;
  opened: { units: number; cost: number; cost_unknown: number; pulls_value: number; net: number | null };
  kept: { units: number; value: number; cost: number }; sold: { units: number; proceeds: number; realised: number } };
export type OpeningReport = { openings: OpeningRow[]; products: OpeningProduct[]; hit_threshold: number;
  totals: { openings: number; units: number; cost: number | null; pulls_value: number | null; net: number | null; roi: number | null;
    hit_rate: number | null; vs_kept: number | null; excluded_unknown_cost: number } };
export type Platform = "vinted" | "cardmarket" | "ebay" | "marktplaats" | "other";
/** A copy is published (has a listing) or not; the old ready / reserved / withdrawn are gone. */
export type SaleStatus = "none" | "listed";
export type Listing = { platform: Platform; asking_price: number; currency: string; listed_at?: string | null; url?: string | null; notes?: string | null; shipping?: number | null; asking_base?: number | null; needs_platform_update?: boolean;
  /** Which copy of the stack (missing = copy 1). */ copy?: number };
/** `status` is the stack's combined status; `copies` has one status per copy ("1", "2"...) once the stack has a sale. */
export type StackSale = { status: SaleStatus; listings: Listing[]; copies?: Record<string, SaleStatus> };
/** Status of one copy; a stack without per-copy data counts as one status for copy 1. */
export const copyStatus = (s: StackSale | null | undefined, copy: number): SaleStatus => s?.copies ? s.copies[String(copy)] ?? "none" : copy === 1 ? s?.status ?? "none" : "none";
export type RemoveExtra = { copy?: number | null; reason?: ExitReason; price?: number | null; currency?: string; note?: string | null;
  platform?: Platform | null; fees?: number | null; shipping_paid?: number | null };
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
export type BulkRemoveResult = { removed: number; copies?: number; failed: number; results: { id: string; ok: boolean; removed?: number; error?: string }[] };
export type TradeSoldParams = { since?: string; until?: string; platform?: string; reason?: string; kind?: string; q?: string; limit?: number; offset?: number };
export type TradeSold = { items: CollectionExit[]; total_lines: number; totals: { cards: number; received: number; realised_known: number; currency_other: Record<string, number> } };
export type CollectionExit = { id: string; card_id: string; quantity: number; reason: ExitReason; price: number | null; currency: string; date: string; note: string | null; created_at: string; platform?: Platform | null; fees?: number | null; shipping_paid?: number | null; realised?: number | null; listed_days?: number | null; delist?: string[]; opening_id?: string | null; total?: number | null; net?: number | null; copies?: number[] | null; published_on?: string[] | null; bundle_id?: string | null; bundle_share?: number | null; card: { name: string; number: string; set: string; image: string | null } | null };

/** Step 18 bundles: money in cents, the shares come from the server (the client does no money maths). */
export type WeightSource = "listing" | "value" | "manual" | "missing";
export type BundleItemIn = { id: string; quantity?: number; copy?: number; copies?: number[]; weight?: number };
/** What the server says about one copy of a stack (published?, where, asking price in base cents, photos). */
export type AvailableCopy = { copy: number; published: boolean; platforms: string[]; ask: number | null; photos: number };
export type BundleSaleBody = { items: BundleItemIn[]; total: number; fees?: number | null; shipping_paid?: number | null; platform?: Platform | null;
  currency?: string; date?: string | null; note?: string | null };
export type BundlePurchaseBody = { items: BundleItemIn[]; total: number; currency?: string; date?: string | null; source?: string | null; note?: string | null };
export type BundleError = { id: string; name: string | null; code: number; msg: string };
export type BundlePreviewItem = { id: string; card_id?: string; name: string | null; quantity: number; stack_quantity?: number; image?: string | null;
  weight: number | null; weight_source: WeightSource; weight_total?: number; share?: number; per_copy?: number; fees?: number | null; shipping_paid?: number | null;
  realised?: number | null; net?: number | null; copies?: number[]; available_copies?: AvailableCopy[]; ambiguous?: boolean; published_on?: string[];
  closes?: { copy: number; platforms: string[]; photos: number }[]; rounding?: number; replaces?: number | null; replaces_currency?: string | null; delist?: string[]; errors: { code: number; msg: string }[] };
export type BundlePreview = { kind: "sale" | "purchase"; items: BundlePreviewItem[]; total: number; currency: string; date: string;
  reference_total: number | null; adjustment: number | null; adjustment_pct: number | null; equal_split?: boolean; realised?: number | null; net?: number; fees_total?: number; shipping_total?: number;
  rounding?: number | null; replaces?: number; delist?: string[]; errors: BundleError[]; ok: boolean };
export type BundleMember = { stack_id: string; card_id: string; name: string; quantity: number; copies?: number[]; weight: number | null; weight_source: WeightSource; share: number;
  per_copy: number; fees?: number | null; shipping_paid?: number | null; exit_id?: string | null; replaced?: number | null };
export type BundleRecord = { id: string; kind: "sale" | "purchase"; status: "ok" | "partial"; total: number; currency: string; date: string; reference_total: number | null;
  adjustment: number | null; platform?: Platform | null; fees?: number | null; shipping_paid?: number | null; source?: string | null; note?: string | null;
  members: BundleMember[]; created_at: string; realised?: number | null; delist?: string[]; net?: number;
  closed?: { name: string; copies: number[]; platforms: string[] }[] };

export type SealedType = "booster_box" | "booster_bundle" | "etb" | "booster_pack" | "tin" | "collection_box" | "blister" | "other" | "bundle" | "commander_deck" | "prerelease_kit";
export type AvailableSet = { id: string; name: string; series: string | null; release_date: string | null; total: number | null; code: string | null; imported: number };
export type SealedIn = { ownership?: "own" | "selling"; place_id?: string | null; set_id: string; type: SealedType; language: string; edition?: string | null; quantity: number; acquired?: AcquiredPatch | null; notes?: string | null; unit_price?: number | null };
export type OtherIn = { name: string; unit_price?: number | null; quantity: number; acquired?: AcquiredPatch | null; notes?: string | null; ownership?: "own" | "selling"; place_id?: string | null };
export type SealedSummary = { stacks: number; units: number; value: number; cost: number; unpriced: number; cost_missing: number };

/** One card version offered by the phone scanner (`/api/scan/*`). Money = cents in the base currency. */
export type ScanCard = {
  id: string; name: string; number: string | null; printed_total: number | null; set: { id: string; name: string };
  year: number | null; rarity: string | null; image: string | null; variants: string[]; price: number | null; language: string;
  edition_note: string | null; owned_qty: number;
  signals?: string[]; match_label?: string | null;
  owned: { condition: string | null; language: string; variant: string | null; grading: unknown; quantity: number }[];
};
export type ScanRead = { number: string | null; printed_total: number | null; set_code: string | null; hp: number | null };
/** What the slab label read as. `grader_seen` false = the grader was guessed from the label layout (confirm it). `cert_sure` false = the cert has a length the grader does not print, so it was not looked up. */
export type ScanSlab = { grader: string | null; grade: number | null; cert: string | null; tier?: string | null; grader_seen?: boolean; cert_sure?: boolean; cert_alt?: string[] };
/** A grader's cert page as read by the server (`status` found | not_found | blocked | unavailable | link_only | invalid). */
export type CertInfo = { grader: string; cert: string; status: string; url: string | null; name?: string | null; number?: string | null;
  printed_total?: number | null; set_name?: string | null; year?: number | null; language?: string | null; variant?: string | null;
  grade?: number | null; tier?: string | null; detail?: string | null };
export type JaSuggest = { id: string; name: string; total: number | null; printed_total: number | null; imported: number; reason: string };
export type JaImportStatus = { state: "idle" | "running" | "done" | "partial" | "error"; set: string | null; done: number; expected: number | null; failed: string[] };
export type ScanCert = { cert: CertInfo; cards: ScanCard[]; how_exact: "exact" | "likely" | "possible" | "none"; needs_confirm: boolean; cached: boolean; report_url: string | null; warnings?: { code: string; text: string }[] };
export type ScanIdentify = { text: string; confidence: "high" | "medium" | "low" | "none"; names: string[]; total: number; cards: ScanCard[]; read?: ScanRead | null; exact?: boolean; slab?: ScanSlab | null; detected?: boolean; cert?: ScanCert | null };
export type ScanSearch = { total: number; page: number; cards: ScanCard[] };
export type PhotoKind = "front" | "back" | "corner" | "surface" | "slab_front" | "slab_back" | "other";
export type Photo = { id: string; stack_id: string; copy: number; kind: PhotoKind; cover: boolean; order: number; w: number; h: number; bytes: number; created_at: string };
export const photoUrl = (id: string, size: "full" | "thumb" = "full") => `${BASE}/api/photos/${id}?size=${size}`;
export type ScanAdded = { label: string; stack: { id: string; quantity: number; type_conflict?: boolean; duplicate?: boolean }; event: ScanEvent };
export type ScanEvent = { id: string; at: string; kind?: "add" | "undo"; card_id: string; label: string; quantity_added: number; quantity_after: number; type_conflict: boolean;
  condition?: string | null; language?: string | null; grading?: unknown; session_id?: string | null; undoes?: string | null };
export type ScanSession = { id: string; created_at: string; mode: "raw" | "slab" | "deck" };
export type ScanUndone = { label: string; quantity: number; deleted: boolean; event_id: string };
export type ScanStatus = { enabled: boolean; url: string | null; login: string | null };

export type FetchLog = { status: string; detail: string | null; url: string | null; fetched_at: string | null };
export type FetcherStatus = { up: boolean; browser?: string; sites?: Record<string, string>; last_error?: string | null; detail?: string };

export type AlertRule = {
  id: string; description: string; scope: "stack" | "card" | "total" | "wish"; op: "above" | "below" | "up_pct" | "down_pct";
  threshold: number; days: number | null; kind: "any" | "sold" | "market"; include_estimated: boolean;
  enabled: boolean; triggered: boolean; last_value: number | null; last_pct: number | null; last_eval: string | null;
};
export type AlertEvent = {
  id: string; type: "alert" | "system" | "reprice" | "sold_comp" | "digest"; rule: string; card_id: string | null; name: string | null;
  /** Step 14C: one `digest` per game and day. `top` = the biggest gaps, `link` = where the detail is. */
  moved?: number; sold?: number; top?: { name: string | null; platform: string; pct: number }[]; link?: string;
  value?: number; prev?: number | null; pct?: number | null; price_kind?: string | null; thin?: boolean;
  estimated?: boolean; source?: string | null; fired_at: string; read: boolean;
};
/** Step 14A: latest `daily_update` job fields (absent before the first run) + age / due. */
export type DailyUpdateState = {
  id?: string; status?: "running" | "ok" | "partial" | "error" | "interrupted"; started_at?: string; finished_at?: string | null;
  stats?: { phase: string | null; summary: string | null; phases: { name: string; status: string; detail: string }[] };
  last_success: string | null; age_h: number | null; due: boolean;
};
/** Step 15C: `pop_fetch` job (fields absent before the first run). */
export type PopFetchState = {
  id?: string; status?: "running" | "ok" | "partial" | "error" | "interrupted" | "cancelled"; started_at?: string; finished_at?: string | null;
  error?: string | null; control?: string | null;
  stats?: { grader: string; sets_total: number; sets_done: number; current: string | null; cards_updated: number; unmatched_n: number;
    unmatched: { set: string; id: string; name: string | null; number: string | null; reason: string }[];
    needs_confirm: { set_id: string; name: string; candidates: { name: string; url: string }[] }[]; errors: string[]; summary: string | null;
    /** extension route: pages waiting / done in the queue */ via?: "extension"; queue?: Record<string, number> };
} | null;
export type PopGrader = { grader: string; via: "fetcher" | "extension"; label: string };
export type AlertIn = {
  scope: string; item_id?: string; card_id?: string; wish_id?: string; op: string; threshold: number; days?: number;
  kind: string; include_estimated: boolean;
};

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

export type AcqType = "purchased" | "pulled" | "traded" | "gift" | "other";
/** Cost + how a stack was acquired. `price` = cents PER COPY (null = unknown, 0 = free). */
export type Acquired = { type?: AcqType | null; price?: number | null; currency?: string; date?: string | null; source?: string | null };
/** Partial edit: only keys present are applied, null clears. */
export type AcquiredPatch = Acquired;
export type AcqEdit = { id: string; action: "edit" | "bulk" | "merge" | "import" | "restore"; at: string; before: Acquired | null; after: Acquired | null };

/** Totals of the whole filtered set (not just the page). Money = cents; pl is null when no stack has cost + value. */
export type CollectionTotals = { stacks: number; cards: number; value: number; cost: number; pl: number | null; pl_ex_pulled: number | null;
  cost_basis_cost: number; cost_basis_cost_ex_pulled: number; cost_missing: number; needs_price: number; unpriced: number; listed_stacks?: number; listed_value?: number; 
  /** Step 11, only with the grading projection: stacks worth grading, sum of the positive net at grade 9 x copies */
  worth_stacks?: number; grading_potential?: number };
/** One grade of the grading projection (Singles). Cents per copy, base currency; null = no graded price (never the raw price). */
export type GradeCell = { value: number; net: number | null; estimated: boolean; thin: boolean; sample_size: number | null;
  price_kind: string | null; source: string | null; grade_key_used: string | null; match: string };
/** Population (Step 13, information only): copies graded at each grade by this grader; null = unknown, 0 = a real zero. */
export type GradePop = { "8": number | null; "9": number | null; "10": number | null; total: number | null; as_of: string | null;
  /** Step 15: where the numbers come from. `official` = the grader's own report (cgc, psa ...), else the PriceCharting copy.
   *  `top` = Pristine / Perfect / Black Label counts, tooltip only, never part of the "10". */
  source?: string | null; official?: boolean; top?: Record<string, number> | null; url?: string | null };
export type GradeUpside = { company: string; fee: number; raw_unit: number | null; grades: Record<"8" | "9" | "10", GradeCell | null>;
  best_net: number | null; worth: boolean; pop?: GradePop };
export type GradingDefaults = { company: string; fee: number; min_net: number };
export type CollectionPage = { total: number; items: any[]; totals?: CollectionTotals; grading?: GradingDefaults };
export type FacetValue = { value: string; count: number; label?: string };
export type CollectionFacets = { sets: FacetValue[]; rarities: FacetValue[]; types: FacetValue[]; languages: FacetValue[];
  conditions: FacetValue[]; graders: FacetValue[]; grades: FacetValue[]; platforms: FacetValue[]; sale_statuses: FacetValue[] };
export type DeckPool = { stacks: number; cards: number; value: number; unpriced: number };
export type DeckBulkItem = { card_id: string; variant: string | null; language: string; quantity: number; ownership?: "own" | "selling"; place_id?: string | null };
export type OwnershipMoveResult = { to: "own" | "selling"; moved: number; failed: number; copies: number;
  results: { id: string; ok: boolean; moved?: number; stack_id?: string; error?: string }[] };
// ---- missing cards / owned check (Step 10C) ----
export type OwnWhere = { source: "collection" | "deck"; id: string; quantity: number; grader: string | null; grade: string | null; places: { place_id: string; path: string; quantity: number }[]; unplaced: number };
export type CompletionSet = { set_id: string; name: string | null; release_date: string | null; official_total: number | null; language: string; base_total: number; base_owned: number; secret_total: number; secret_owned: number; copies: number };
export type CompletionCard = { id: string; name: string; number: string; rarity: string | null; images: any; kind: "base" | "secret"; owned: boolean; copies: number; where: OwnWhere[] };
export type CompletionDetail = { set_id: string; name: string | null; official_total: number | null; scope: string; show: string; total: number; owned: number; cards: CompletionCard[] };

// ---- storage places (Step 10B) ----
export type PlaceType = "box" | "binder" | "ETB" | "folder" | "slab case" | "other";
export const PLACE_TYPES: PlaceType[] = ["box", "binder", "ETB", "folder", "slab case", "other"];
export type Place = { id: string; name: string; type: PlaceType; parent_id: string | null; note: string | null; path: string; depth: number };
export type PlaceBucket = { copies: number; stacks: number; value: number; unpriced: number };
export type PlaceNode = Place & { direct: PlaceBucket; total: PlaceBucket };
export type PlacesWhere = { ownership: string; places: PlaceNode[]; no_place: PlaceBucket; totals: { copies: number; value: number; unpriced: number } };
export type PlaceCardRow = { source: "collection" | "deck"; id: string; quantity: number; here: number; ownership: "own" | "selling"; value: number | null;
  places: { place_id: string; path: string; quantity: number }[]; card: any };
export type PlaceCards = { place_id: string; total: number; copies: number; value: number; unpriced: number; items: PlaceCardRow[] };
export type PlaceRule = { set_id: string; set_name: string | null; place_id: string; path: string | null };
export type PlaceProposal = { key: string; source: "collection" | "deck"; id: string; unplaced: number; place_id: string; path: string; ownership: string; card: any };
export type PlaceMoveResult = { place_id: string | null; moved: number; failed: number; copies: number; results: { id: string; ok: boolean; moved?: number; error?: string }[] };
export type PlacesSummary = { places: number; no_place: PlaceBucket; totals: { copies: number; value: number; unpriced: number }; top: { id: string; path: string; copies: number; value: number; unpriced: number }[] };
export type DeckCardsPage = { total: number; items: any[]; totals?: CollectionTotals; pool: DeckPool };
export type DeckLevel = "beginner" | "intermediate" | "advanced";
export type DeckPower = "casual" | "mid" | "strong";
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
export type MysteryType = "booster" | "box";
export type MysteryState = "active" | "queued" | "listed" | "sold";
export type MysteryPickIn = { source: "collection" | "deck"; stack_id: string; quantity: number };
export type MysteryPickOut = MysteryPickIn & { card_id: string; name: string; unit_value: number };
export type MysteryProposal = { picks: MysteryPickOut[]; total: number; ratio: number; reached: boolean; seed: number; pool: number; pool_copies: number; ratio_min: number; ratio_max: number };
export type MysteryItem = { source: "collection" | "deck"; stack_id: string; card_id: string; name: string; kind: string; quantity: number; unit_value: number | null };
export type MysteryProduct = { id: string; type: MysteryType; price: number; currency: string; state: MysteryState; include_slabs: boolean; stack_id: string; card_id: string;
  title: string; description: string; category: string; condition: string; parcel: "small" | "medium" | "large"; url: string | null; items: MysteryItem[]; copies: number;
  contents_value: number; unpriced_items: number; ratio: number | null; photos: number; created_at: string; updated_at: string };
export type MysteryCandidate = { source: "collection" | "deck"; stack_id: string; card_id: string; name: string; free: number; unit_value: number };
export type MysterySettings = { ratio_min: number; ratio_max: number };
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
export type PresetScope = "collection" | "wishlist";
export type Preset = { id: string; name: string; scope: PresetScope; query: Record<string, string> };

const candBody = (p: DeckProposal) => ({ name: p.name, level: p.level, power: p.power, theme: p.theme, energy: p.energy,
  cards: p.cards.map((c) => ({ stack_id: c.stack_id, quantity: c.quantity })) });

export const api = {
  games: () => req<GamesResponse>("/api/games"),
  cards: (p: Record<string, unknown>) => req<any>("/api/cards" + qs(p)),
  card: (id: string) => req<any>(`/api/cards/${encodeURIComponent(id)}`),
  priceHistory: (id: string, p: { source?: string[]; kind?: string; grade_key?: string; days?: number } = {}) =>
    req<any[]>(`/api/cards/${encodeURIComponent(id)}/prices` + qs(p)),
  priceMatrix: (id: string) => req<any>(`/api/cards/${encodeURIComponent(id)}/price-matrix`),
  priceSources: () => req<any[]>("/api/admin/price-sources"),
  addSale: (id: string, b: unknown) => req<any>(`/api/cards/${encodeURIComponent(id)}/sales`, post(b)),
  cardCompare: (id: string, p: { company?: string; grade?: number; variant?: string } = {}) =>
    req<any>(`/api/cards/${encodeURIComponent(id)}/compare` + qs(p)),
  findVariants: (id: string) => req<{ variants: string[]; found: Record<string, string> }>(`/api/cards/${encodeURIComponent(id)}/find-variants`, { method: "POST" }),
  cardMatches: (id: string) => req<any>(`/api/cards/${encodeURIComponent(id)}/match`),
  confirmMatch: (id: string, source: string, url: string) =>
    req<any>(`/api/cards/${encodeURIComponent(id)}/match/${source}`, post({ url })),
  clearMatch: (id: string, source: string) =>
    req<void>(`/api/cards/${encodeURIComponent(id)}/match/${source}`, { method: "DELETE" }),
  fetchStatus: (id: string) => req<Record<string, FetchLog | null>>(`/api/cards/${encodeURIComponent(id)}/fetch-status`),
  fetcherStatus: () => req<FetcherStatus>("/api/admin/fetcher-status"),
  sets: (withStats = false, language?: string) => req<any[]>("/api/sets" + qs({ with_stats: withStats || undefined, language })),
  filters: () => req<any>("/api/filters"),
  ownedItems: (cardId: string) => req<any>("/api/collection" + qs({ card_id: cardId })),
  collection: (p: Record<string, unknown>) => req<CollectionPage>("/api/collection" + qs(p)),
  collectionFacets: (kind?: string, ownership?: string) => req<CollectionFacets>("/api/collection/facets" + qs({ kind, ownership })),
  moveOwnership: (kind: "collection" | "deck", moves: { id: string; quantity?: number }[], to: "own" | "selling") =>
    req<OwnershipMoveResult>(kind === "deck" ? "/api/deck-cards/move-ownership" : "/api/collection/move-ownership", post({ moves, to })),
  completionSets: (language?: string) => req<CompletionSet[]>("/api/completion/sets" + qs({ language })),
  completionSet: (id: string, p: { scope?: string; show?: string; language?: string } = {}) => req<CompletionDetail>(`/api/completion/sets/${encodeURIComponent(id)}` + qs(p)),
  places: () => req<Place[]>("/api/places"),
  createPlace: (b: { name: string; type: PlaceType; parent_id: string | null; note?: string | null }) => req<Place>("/api/places", post(b)),
  patchPlace: (id: string, b: Partial<{ name: string; type: PlaceType; parent_id: string | null; note: string | null }>) =>
    req<Place>(`/api/places/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deletePlace: (id: string, clear = false) => req<{ deleted: boolean; unplaced: number }>(`/api/places/${id}` + qs({ clear: clear || undefined }), { method: "DELETE" }),
  moveToPlace: (source: "collection" | "deck", moves: { id: string; quantity?: number; from_place?: string }[], place_id: string | null) =>
    req<PlaceMoveResult>("/api/places/move", post({ source, moves, place_id })),
  placesWhere: (ownership: string) => req<PlacesWhere>("/api/places/where" + qs({ ownership })),
  placesSummary: (ownership = "all") => req<PlacesSummary>("/api/dashboard/places" + qs({ ownership })),
  placeCards: (id: string, p: { ownership?: string; recursive?: boolean; source?: string } = {}) => req<PlaceCards>(`/api/places/${id}/cards` + qs(p)),
  placeRules: () => req<PlaceRule[]>("/api/places/rules"),
  setPlaceRule: (set_id: string, place_id: string) => req<PlaceRule>("/api/places/rules", { method: "PUT", body: JSON.stringify({ set_id, place_id }) }),
  deletePlaceRule: (set_id: string) => req<{ deleted: boolean }>(`/api/places/rules/${encodeURIComponent(set_id)}`, { method: "DELETE" }),
  placeProposals: () => req<{ total: number; copies: number; items: PlaceProposal[] }>("/api/places/proposals"),
  applyPlaceProposals: (keys?: string[]) => req<{ stacks: number; copies: number }>("/api/places/proposals/apply", post({ keys: keys ?? null })),
  presets: (scope: PresetScope) => req<Preset[]>("/api/collection/presets" + qs({ scope })),
  savePreset: (b: { name: string; scope: PresetScope; query: Record<string, string> }) => req<Preset>("/api/collection/presets", post(b)),
  deletePreset: (id: string) => req<void>(`/api/collection/presets/${id}`, { method: "DELETE" }),
  exportCollectionUrl: (format: "json" | "csv") => `${BASE}/api/collection/export${qs({ format, game: activeGame })}`,
  importCollection: async (file: File, format: "json" | "csv", mode: "set" | "add") => {
    const r = await fetch(`${BASE}/api/collection/import${qs({ format, mode })}`, { method: "POST", body: file, headers: { "X-Moc-Game": activeGame } });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new ApiError(typeof body.detail === "string" ? body.detail : r.statusText, r.status);
    return body as { created: number; updated: number; errors: { row: number; error: string }[] };
  },
  patchStack: (id: string, b: { acquired?: AcquiredPatch; notes?: string | null }) =>
    req<any>(`/api/collection/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  bulkAcquired: (ids: string[], acquired: AcquiredPatch) =>
    req<{ updated: number; unchanged: number; missing: string[] }>("/api/collection/bulk-acquired", post({ ids, acquired })),
  stackHistory: (id: string) => req<AcqEdit[]>(`/api/collection/${id}/history`),
  restoreEdit: (id: string, editId: string) => req<any>(`/api/collection/${id}/history/${editId}/restore`, { method: "POST" }),
  collectionSummary: () => req<any>("/api/collection/summary"),
  addToCollection: (b: unknown) => req<any>("/api/collection", post(b)),
  removeFromCollection: (id: string, quantity = 1, extra: RemoveExtra = {}) =>
    req<{ deleted: boolean; quantity: number; removed: number; realised?: number | null; delist?: string[] }>(`/api/collection/${id}/remove`, post({ quantity, ...extra })),
  openProduct: (id: string, b: OpenProductIn) => req<OpenResult>(`/api/collection/${id}/open`, post(b)),
  openingsReport: () => req<OpeningReport>("/api/openings/report"),
  addOpeningPulls: (openingId: string, pulled: PullIn[]) => req<{ opening_id: string; pulled: PullOut[] }>(`/api/openings/${openingId}/pulls`, post({ pulled })),
  bulkRemoveStacks: (ids: string[], reason: ExitReason, note?: string | null) =>
    req<BulkRemoveResult>("/api/collection/bulk-remove", post({ ids, reason, note: note || null })),
  setSale: (id: string, b: { status: SaleStatus; listings: Listing[]; copy?: number }) => req<{ id: string; sale: StackSale }>(`/api/collection/${id}/sale`, { method: "PUT", body: JSON.stringify(b) }),
  listingPack: (b: { ids: string[]; platform: "vinted" | "cardmarket"; strategy: PackStrategy; pct: number }) =>
    req<ListingPack>("/api/collection/listing-pack", post(b)),
  listingPackCsvUrl: (ids: string[], strategy: PackStrategy, pct: number) =>
    `${BASE}/api/collection/listing-pack.csv${qs({ ids: ids.join(","), strategy, pct, game: activeGame })}`,
  publishConfirm: (items: PublishRow[]) => req<PublishConfirmResult>("/api/publish/confirm", post({ items })),
  publishQueue: (states?: PublishState[], itemId?: string) => req<PublishEntry[]>(`/api/publish/queue${qs({ state: states, item_id: itemId })}`),
  publishRemoveVinted: (itemId: string) => req<{ item_id: string; removed_entries: number; dropped_listings: number }>(`/api/publish/stack/${encodeURIComponent(itemId)}/remove`, { method: "POST" }),
  publishMarkPublished: (id: string, url: string) => req<PublishEntry>(`/api/publish/queue/${id}/result`, post({ state: "published", url })),
  publishAct: (id: string, act: "cancel" | "retry" | "release") => req<PublishEntry>(`/api/publish/queue/${id}/${act}`, { method: "POST" }),
  photosZipUrl: (id: string, copy?: number) => `${BASE}/api/collection/${id}/photos.zip${qs({ copy })}`,
  salesReport: () => req<SalesReport>("/api/collection/sales/report"),
  tradeReport: (since?: string, until?: string) => req<TradeReport>(`/api/trade/report${qs({ since, until })}`),
  tradePurchases: (p: TradePurchaseParams) => req<TradePurchases>(`/api/trade/purchases${qs(p)}`),
  bundleSalePreview: (b: BundleSaleBody) => req<BundlePreview>("/api/collection/bundles/sale/preview", post(b)),
  bundleSale: (b: BundleSaleBody) => req<BundleRecord>("/api/collection/bundles/sale", post(b)),
  bundlePurchasePreview: (b: BundlePurchaseBody) => req<BundlePreview>("/api/collection/bundles/purchase/preview", post(b)),
  bundlePurchase: (b: BundlePurchaseBody) => req<BundleRecord>("/api/collection/bundles/purchase", post(b)),
  bundles: (kind?: "sale" | "purchase") => req<BundleRecord[]>(`/api/collection/bundles${qs({ kind })}`),
  tradeSold: (p: TradeSoldParams) => req<TradeSold>(`/api/trade/sold${qs(p)}`),
  collectionExits: () => req<CollectionExit[]>("/api/collection/exits"),
  collectionExitsOf: (cardId: string) => req<CollectionExit[]>(`/api/collection/exits${qs({ card_id: cardId })}`),
  deleteItem: (id: string) => req<void>(`/api/collection/${id}`, { method: "DELETE" }),
  history: (days: number) => req<any[]>(`/api/dashboard/history?days=${days}`),
  breakdown: (by: string) => req<any[]>(`/api/dashboard/breakdown?by=${by}`),
  movers: (days = 7) => req<any>(`/api/dashboard/movers?days=${days}`),
  jobs: () => req<any[]>("/api/admin/jobs"),
  status: () => req<any>("/api/admin/status"),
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
  fetchCardPrices: (id: string, b: { sources?: string[]; force?: boolean } = {}) =>
    req<{ started: boolean; cards: number }>(`/api/cards/${encodeURIComponent(id)}/fetch-prices`, post(b)),
  wishlist: (cardId?: string) => req<WishEntry[]>("/api/wishlist" + qs({ card_id: cardId })),
  wishlistPrices: () => req<WishPrices>("/api/wishlist/prices"),
  addWish: (b: WishIn) => req<WishEntry>("/api/wishlist", post(b)),
  patchWish: (id: string, b: { target_price?: number | null; note?: string | null; alert?: boolean }) =>
    req<WishEntry>(`/api/wishlist/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  bulkRemoveWishes: (ids: string[]) => req<BulkRemoveResult>("/api/wishlist/bulk-remove", post({ ids })),
  sealedTypes: () => req<{ value: SealedType; label: string }[]>("/api/sealed/types"),
  addSealed: (b: SealedIn) => req<any>("/api/sealed", post(b)),
  addOther: (b: OtherIn) => req<any>("/api/others", post(b)),
  otherEntries: (q?: string) => req<{ id: string; name: string; manual_price: number | null }[]>("/api/others" + qs({ q })),
  setUnitPrice: (id: string, unit_price: number) => req<any>(`/api/collection/${id}`, { method: "PATCH", body: JSON.stringify({ unit_price }) }),
  removeWish: (id: string) => req<void>(`/api/wishlist/${id}`, { method: "DELETE" }),
  reprice: () => req<RepriceTable>("/api/reprice"),
  repriceConfirm: (b: { item_id: string; platform: Platform; asking_price: number; copy?: number }) => req<{ id: string }>("/api/reprice/confirm", post(b)),
  repriceEvaluate: () => req<{ price_moves: number; sold_comps: number }>("/api/reprice/evaluate", post({})),
  alerts: () => req<AlertRule[]>("/api/alerts"),
  createAlert: (b: AlertIn) => req<AlertRule>("/api/alerts", post(b)),
  patchAlert: (id: string, b: Partial<Pick<AlertRule, "enabled" | "include_estimated" | "kind" | "threshold">>) =>
    req<AlertRule>(`/api/alerts/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deleteAlert: (id: string) => req<void>(`/api/alerts/${id}`, { method: "DELETE" }),
  alertEvents: (unread = false) => req<AlertEvent[]>("/api/alerts/events" + qs({ unread: unread || undefined })),
  markAlertsRead: (ids?: string[]) => req<{ marked: number }>("/api/alerts/events/read", post({ ids })),
  alertUnread: () => req<{ count: number }>("/api/alerts/unread-count"),
  evaluateAlerts: () => req<{ fired: number; listings?: { price_moves: number; sold_comps: number } }>("/api/alerts/evaluate", { method: "POST" }),
  dailyUpdate: () => req<{ started: boolean }>("/api/admin/daily-update", { method: "POST" }),
  popGraders: () => req<PopGrader[]>("/api/admin/pop-graders"),
  popFetch: (b: { grader: string; scope: "owned" | "sets"; set_ids?: string[] }) =>
    req<{ started: boolean; open_url?: string | null; items?: number }>("/api/admin/pop-fetch", { method: "POST", body: JSON.stringify(b) }),
  popFetchCurrent: () => req<PopFetchState>("/api/admin/pop-fetch/current"),
  popFetchControl: (action: "pause" | "resume" | "cancel") =>
    req<{ ok: boolean }>("/api/admin/pop-fetch/control", { method: "POST", body: JSON.stringify({ action }) }),
  popSetConfirm: (b: { grader: string; set_id: string; url: string }) =>
    req<{ url: string; confirmed: boolean }>("/api/admin/pop-sets", { method: "POST", body: JSON.stringify(b) }),
  dailyUpdateCurrent: () => req<DailyUpdateState>("/api/admin/daily-update/current"),
  snapshot: () => req<any>("/api/admin/snapshot", { method: "POST" }),
  scanMe: () => req<{ ok: boolean }>("/api/scan/me"),
  scanIdentify: (photo: Blob, slab = false) =>
    req<ScanIdentify>("/api/scan/identify" + qs({ slab: slab ? 1 : undefined }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  scanCert: (grader: string, cert: string, opts: { refresh?: boolean; grade?: number | null; tier?: string | null } = {}) =>
    req<ScanCert>("/api/scan/cert" + qs({ grader, cert, refresh: opts.refresh ? 1 : undefined, grade: opts.grade ?? undefined, tier: opts.tier ?? undefined })),
  scanSearch: (q: string, page = 1) => req<ScanSearch>("/api/scan/search" + qs({ q, page })),
  scanAdd: (b: unknown, sessionId?: string | null) => req<ScanAdded>("/api/scan/add" + qs({ session_id: sessionId }), post(b)),
  jaSuggest: (p: { code?: string | null; total?: number | null; set_name?: string | null; q?: string }) =>
    req<{ sets: JaSuggest[] }>("/api/scan/ja/suggest" + qs({ code: p.code || undefined, total: p.total || undefined, set_name: p.set_name || undefined, q: p.q || undefined })),
  jaImport: (set: string) => req<{ started: boolean; set: string }>("/api/scan/ja/import" + qs({ set }), { method: "POST" }),
  jaImportStatus: () => req<JaImportStatus>("/api/scan/ja/import"),
  scanLookup: (number: string, set?: string) => req<ScanIdentify>("/api/scan/lookup" + qs({ number, set: set || undefined })),
  photos: (stackId: string) => req<Photo[]>(`/api/collection/${stackId}/photos`),
  uploadPhoto: (stackId: string, photo: Blob, kind: PhotoKind = "other", copy?: number) =>
    req<Photo>(`/api/collection/${stackId}/photos` + qs({ kind, copy }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  scanPhoto: (stackId: string, photo: Blob, kind: PhotoKind = "other") =>
    req<Photo>("/api/scan/photo" + qs({ stack_id: stackId, kind }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  patchPhoto: (id: string, b: { kind?: PhotoKind; cover?: boolean; position?: number }) =>
    req<Photo>(`/api/photos/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deletePhoto: (id: string) => req<void>(`/api/photos/${id}`, { method: "DELETE" }),
  photoStats: () => req<{ count: number; bytes: number }>("/api/photos/stats"),
  scanUndo: (eventId: string) => req<ScanUndone>("/api/scan/undo", post({ event_id: eventId })),
  scanAddDeck: (b: { card_id: string; variant: string | null; language: string; quantity: number; ownership?: "own" | "selling" }, sessionId?: string | null) =>
    req<ScanAdded>("/api/scan/add-deck" + qs({ session_id: sessionId }), post(b)),
  deckCards: (p: Record<string, unknown>) => req<DeckCardsPage>("/api/deck-cards" + qs(p)),
  deckCardsFacets: (ownership?: string) => req<DeckCardsFacets>("/api/deck-cards/facets" + qs({ ownership })),
  deckCardsCalculatePrices: (onlyMissing = true) => req<{ started: boolean }>("/api/deck-cards/prices" + qs({ only_missing: onlyMissing }), { method: "POST" }),
  deckCardsBulkAdd: (items: DeckBulkItem[]) => req<{ added_cards: number; added_copies: number; stacks: number }>("/api/deck-cards/bulk-add", post({ items })),
  deckCardsSetCounts: (set: string) => req<Record<string, number>>("/api/deck-cards/set-counts" + qs({ set })),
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
  mysterySettings: () => req<MysterySettings>("/api/mystery/settings"),
  mysterySettingsPut: (b: MysterySettings) => req<MysterySettings>("/api/mystery/settings", { method: "PUT", body: JSON.stringify(b) }),
  mysteryPropose: (b: { type: MysteryType; price: number; include_slabs?: boolean; seed?: number; ratio_min?: number; ratio_max?: number }) =>
    req<MysteryProposal>("/api/mystery/propose", post(b)),
  mysteryList: () => req<MysteryProduct[]>("/api/mystery"),
  mysteryGet: (id: string) => req<MysteryProduct>(`/api/mystery/${id}`),
  mysteryCreate: (b: { type: MysteryType; price: number; include_slabs?: boolean; picks: MysteryPickIn[] }) => req<MysteryProduct>("/api/mystery", post(b)),
  mysteryPatch: (id: string, b: Partial<Pick<MysteryProduct, "title" | "description" | "price" | "category" | "parcel" | "condition" | "url">>) =>
    req<MysteryProduct>(`/api/mystery/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  mysteryRedraft: (id: string) => req<MysteryProduct>(`/api/mystery/${id}/redraft`, { method: "POST" }),
  mysteryCandidates: (id: string, q?: string) => req<MysteryCandidate[]>(`/api/mystery/${id}/candidates` + qs({ q })),
  mysteryAddItems: (id: string, picks: MysteryPickIn[]) => req<MysteryProduct>(`/api/mystery/${id}/items`, post({ picks })),
  mysteryRemoveItems: (id: string, picks: MysteryPickIn[]) => req<MysteryProduct>(`/api/mystery/${id}/items/remove`, post({ picks })),
  mysteryDissolve: (id: string) => req<{ dissolved: boolean; copies: number }>(`/api/mystery/${id}/dissolve`, { method: "POST" }),
  mysteryQueue: (id: string) => req<{ id: string; mode: string }>(`/api/mystery/${id}/queue`, { method: "POST" }),
  mysteryPhotos: (id: string) => req<Photo[]>(`/api/mystery/${id}/photos`),
  uploadMysteryPhoto: (id: string, photo: Blob, kind: PhotoKind = "other") =>
    req<Photo>(`/api/mystery/${id}/photos` + qs({ kind }), { method: "POST", body: photo, headers: { "content-type": photo.type || "image/jpeg" } }),
  deckListings: () => req<DeckListing[]>("/api/deck-listings"),
  deckListingCreate: (b: { kind: ListingKind; deck_ids: string[]; level?: DeckLevel; discount_pct?: number }) => req<DeckListing>("/api/deck-listings", post(b)),
  deckListingPatch: (id: string, b: Partial<Pick<DeckListing, "title" | "description" | "price" | "discount_pct" | "category" | "parcel" | "condition" | "url">>) =>
    req<DeckListing>(`/api/deck-listings/${id}`, { method: "PATCH", body: JSON.stringify(b) }),
  deckListingRedraft: (id: string) => req<DeckListing>(`/api/deck-listings/${id}/redraft`, { method: "POST" }),
  deckListingDelete: (id: string) => req<{ deleted: boolean }>(`/api/deck-listings/${id}`, { method: "DELETE" }),
  deckListingQueue: (id: string) => req<{ id: string; mode: string }>(`/api/deck-listings/${id}/queue`, { method: "POST" }),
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
  scanGames: () => req<{ games: { id: string; label: string; slabs: boolean }[] }>("/api/scan/games"),
  scanSession: () => req<{ session: ScanSession | null }>("/api/scan/session"),
  scanStartSession: (mode: "raw" | "slab" | "deck" = "raw") => req<ScanSession>("/api/scan/sessions", post({ mode })),
  scanCloseSession: (id: string) => req<void>(`/api/scan/sessions/${id}`, { method: "DELETE" }),
  scanStatus: () => req<ScanStatus>("/api/scan/status"),
  scanEvents: (after?: string | null, sessionId?: string | null) => req<{ events: ScanEvent[]; latest: string | null }>("/api/scan/events" + qs({ after, session_id: sessionId })),
};

export const money = (cents: number | null | undefined, cur = "EUR") =>
  cents == null ? "—" : new Intl.NumberFormat(undefined, { style: "currency", currency: cur }).format(cents / 100);

/** Bulk refresh selections: all owned / never fetched / stale > N days / most valuable first / one stack. */
export type FetchMode = "all" | "never" | "stale" | "valuable" | "stack";
/** Which cards a bulk run covers; "both" = collection first, then wishlist-only cards. */
export type FetchScope = "collection" | "wishlist" | "both";
export type WishPrices = { cards: number; fresh: number; stale: number; never: number; fresh_days: number };

export const FETCHER_START_CMD = "cd fetcher && .venv/bin/python -m fetcher";
/** Scraped price sources (fetched on demand through the host fetcher). Mirrors `SCRAPED` in app/providers/price. */
export const SCRAPED_SOURCES = ["pricecharting", "cardmarket_web", "altxyz"] as const;

export const ago = (iso: string | null | undefined) => {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso.endsWith("Z") || /[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z").getTime()) / 1000;
  if (s < 90) return "just now";
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 129600) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
};
