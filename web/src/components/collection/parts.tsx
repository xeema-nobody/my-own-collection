import { Badge } from "../ui";
import { money } from "../../lib/api";
import { variantTag } from "../../lib/variants";
import { conditionText } from "../../lib/conditions";

/** Why a value is not an exact-grade price; "" = exact. */
export function whyEstimated(i: any): string {
  const why = [] as string[];
  if (i.match === "bucket") why.push(`company-agnostic ${i.grade_key_used} price, not ${i.grading?.company} ${i.grading?.grade}`);
  else if (i.match === "lower") why.push(`no ${i.grading?.company} ${i.grading?.grade} price, using lower grade ${i.grade_key_used}`);
  else if (i.match === "needs_graded_price") why.push("no graded price yet, not counted");
  if (i.estimated && i.match === "exact") why.push("base print price, no price for this variant");
  return why.join("; ");
}

/** "6 Dec 14:32" in local time; old data without a fetch time falls back to the observation day. */
export function fetchedLabel(i: any): string | null {
  const t = i.fetched_at as string | null | undefined;
  if (t) {
    const d = new Date(/Z$|[+-]\d\d:\d\d$/.test(t) ? t : `${t}Z`);
    if (!isNaN(d.getTime())) return d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }
  return i.observed_on ?? null;
}

export const KIND_TONE = { sold: "ok", market: "neutral", ask: "warn" } as const;

/** `plain` = just the price (≈ when estimated), no source-kind badge (Singles table). */
export function Value({ i, plain = false }: { i: any; plain?: boolean }) {
  if (i.needs_price) return <Badge tone="warn" title="A slab is not worth its raw copy, so it is left out of totals until a graded price is fetched">needs price</Badge>;
  if (i.value == null) return <span className="text-muted" title="No price for this grade">no price</span>;
  const why = whyEstimated(i);
  // Singles with several copies: the main figure is ONE copy's price (comparable with Asking), the whole stack in grey below.
  const stack = plain && i.quantity > 1;
  const main = stack ? Math.round(i.value / i.quantity) : i.value;
  const row = <span className="inline-flex items-center justify-end gap-1.5" title={i.headline_rule ?? ""}>
    {why && <span title={why} className="text-warn">≈</span>}<span className="font-semibold">{money(main)}</span>
    {!plain && <Badge tone={KIND_TONE[i.price_kind as keyof typeof KIND_TONE] ?? "neutral"}>{i.price_kind}</Badge>}</span>;
  if (!stack) return row;
  return <div>{row}<div className="text-xs text-muted" title={`${i.quantity} copies`}>{money(i.value)} for {i.quantity}</div></div>;
}

/** Singles "Fetched" cell: when the price behind the value was last fetched (own sortable column next to Value). */
export function FetchedCell({ i }: { i: any }) {
  const f = i.value == null ? null : fetchedLabel(i);
  return f ? <span className="whitespace-nowrap text-xs text-muted" title="When this price was last fetched">{f}</span> : <span className="text-muted">—</span>;
}

/** Singles "Asking" cell: what the published copies are listed for. Same rule as the "asking" sort (server): per listed copy its
 *  lowest asking price, summed in base currency; "n of N listed" when only some copies are published. */
export function AskingCell({ i }: { i: any }) {
  const ls: any[] = i.sale?.status === "listed" ? (i.sale.listings ?? []) : [];
  const perCopy = new Map<number, any>();
  for (const l of ls) {
    const c = l.copy ?? 1;
    if (i.sale.copies && i.sale.copies[String(c)] !== "listed") continue;
    const cur = perCopy.get(c);
    if (!cur || (l.asking_base ?? l.asking_price) < (cur.asking_base ?? cur.asking_price)) perCopy.set(c, l);
  }
  const picked = [...perCopy.values()];
  if (picked.length === 0) return <span className="text-muted">—</span>;
  const base = picked.every((l) => l.asking_base != null);
  const cur = picked[0].currency ?? "EUR";
  if (!base && picked.some((l) => (l.currency ?? "EUR") !== cur)) return <span className="text-muted">—</span>;
  const total = picked.reduce((a, l) => a + (base ? l.asking_base : l.asking_price), 0);
  return <span className="whitespace-nowrap" title="Asking price of the published copies">{money(total, base ? undefined : cur)}
    {i.quantity > 1 && <div className="text-xs text-muted">{picked.length} of {i.quantity} listed</div>}</span>;
}

export const detail = (i: any) => i.card?.kind === "sealed" ? `${i.language.toUpperCase()} · Sealed` : `${variantTag(i.variant) ? `${variantTag(i.variant)} · ` : ""}${i.language.toUpperCase()} · ${i.grading ? `${i.grading.company} ${i.grading.grade}` : conditionText(i)}`;
