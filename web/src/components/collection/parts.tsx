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
  return <span className="inline-flex items-center justify-end gap-1.5" title={i.headline_rule ?? ""}>
    {why && <span title={why} className="text-warn">≈</span>}<span className="font-semibold">{money(i.value)}</span>
    {!plain && <Badge tone={KIND_TONE[i.price_kind as keyof typeof KIND_TONE] ?? "neutral"}>{i.price_kind}</Badge>}</span>;
}

/** Singles "Fetched" cell: when the price behind the value was last fetched (own sortable column next to Value). */
export function FetchedCell({ i }: { i: any }) {
  const f = i.value == null ? null : fetchedLabel(i);
  return f ? <span className="whitespace-nowrap text-xs text-muted" title="When this price was last fetched">{f}</span> : <span className="text-muted">—</span>;
}

export const detail = (i: any) => i.card?.kind === "sealed" ? `${i.language.toUpperCase()} · Sealed` : `${variantTag(i.variant) ? `${variantTag(i.variant)} · ` : ""}${i.language.toUpperCase()} · ${i.grading ? `${i.grading.company} ${i.grading.grade}` : conditionText(i)}`;
