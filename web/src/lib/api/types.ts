// Types shared by more than one API domain (Step 20C). No imports: every domain file imports from here.

export type ExitReason = "sold" | "gifted" | "removed" | "opened";
export type Platform = "vinted" | "cardmarket" | "ebay" | "marktplaats" | "other";
/** A copy is published (has a listing) or not; the old ready / reserved / withdrawn are gone. */
export type SaleStatus = "none" | "listed";
export type Listing = { platform: Platform; asking_price: number; currency: string; listed_at?: string | null; url?: string | null; notes?: string | null; shipping?: number | null; asking_base?: number | null; needs_platform_update?: boolean;
  /** Which copy of the stack (missing = copy 1). */ copy?: number };
/** `status` is the stack's combined status; `copies` has one status per copy ("1", "2"...) once the stack has a sale. */
export type StackSale = { status: SaleStatus; listings: Listing[]; copies?: Record<string, SaleStatus> };
export type BulkRemoveResult = { removed: number; copies?: number; failed: number; results: { id: string; ok: boolean; removed?: number; error?: string }[] };
/** Step 23: copies of a stack / exit row that came from an opening or a bundle (label, cost, date are resolved by the server). */
export type OriginRef = { kind: "opening" | "bundle"; id: string; quantity: number; label?: string; cost?: number | null; currency?: string; date?: string | null };
export type CollectionExit = { id: string; card_id: string; quantity: number; reason: ExitReason; price: number | null; currency: string; date: string; note: string | null; created_at: string; platform?: Platform | null; fees?: number | null; shipping_paid?: number | null; realised?: number | null; listed_days?: number | null; delist?: string[]; opening_id?: string | null; total?: number | null; net?: number | null; copies?: number[] | null; published_on?: string[] | null; bundle_id?: string | null; bundle_share?: number | null; origins?: OriginRef[]; card: { name: string; number: string; set: string; image: string | null } | null };
export type PhotoKind = "front" | "back" | "corner" | "surface" | "slab_front" | "slab_back" | "other";
export type Photo = { id: string; stack_id: string; copy: number; kind: PhotoKind; cover: boolean; order: number; w: number; h: number; bytes: number; created_at: string };

export type FetchLog = { status: string; detail: string | null; url: string | null; fetched_at: string | null };

/** Totals of the whole filtered set (not just the page). Money = cents; pl is null when no stack has cost + value. */
export type CollectionTotals = { stacks: number; cards: number; value: number; cost: number; pl: number | null; pl_ex_pulled: number | null;
  cost_basis_cost: number; cost_basis_cost_ex_pulled: number; cost_missing: number; needs_price: number; unpriced: number; listed_stacks?: number; listed_value?: number; 
  /** Step 11, only with the grading projection: stacks worth grading, sum of the positive net at grade 9 x copies */
  worth_stacks?: number; grading_potential?: number };
export type FacetValue = { value: string; count: number; label?: string };
export type DeckPower = "casual" | "mid" | "strong";
