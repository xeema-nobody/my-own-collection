import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, money, type PortfolioGroup } from "../../lib/api";
import { BarList, EmptyState, Kpi, Section, Skeleton } from "../../components/ui";
import { QueryError } from "../../components/QueryState";

const GROUPS: Record<PortfolioGroup["key"], { label: string; to: string; note: string }> = {
  own: { label: "Own", to: "/collection/singles?ownership=own", note: "raw singles you keep" },
  selling: { label: "Selling", to: "/collection/singles?ownership=selling", note: "raw singles for sale" },
  decks: { label: "Deck cards", to: "/decks/cards", note: "cards kept for decks" },
  sealed: { label: "Sealed", to: "/collection/sealed", note: "sealed products" },
  slabs: { label: "Slabs", to: "/collection/slabs", note: "graded cards" },
  others: { label: "Others", to: "/collection/others", note: "accessories, mystery products" },
};

/** Overview > Portfolio: the value of everything held now, each copy counted once, and how much of it is tracked to a purchase. */
export default function Portfolio() {
  const q = useQuery({ queryKey: ["trade", "portfolio"], queryFn: api.portfolio });
  const p = q.data;
  return (
    <div className="space-y-4">
      <QueryError q={q} label="Portfolio" />
      {!p ? (q.isLoading && <Skeleton className="h-24" />) : p.total.copies === 0 ? <EmptyState title="Nothing held yet">Add cards, slabs or sealed products and they show up here.</EmptyState> : (<>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Kpi label="Value now" value={money(p.total.value)} hint={`${p.total.copies} copies in total`} />
          <Kpi label="Cost known" value={money(p.total.cost)} hint={p.total.cost_missing ? `${p.total.cost_missing} copies without a cost` : "every copy has a cost"} />
          <Kpi label="Not priced" value={p.total.unpriced} hint="copies counted, not valued" tone={p.total.unpriced ? "danger" : undefined} />
          <Kpi label="Tracked investments" value={money(p.by_origin.opening + p.by_origin.bundle + p.by_origin.item)} hint="value of copies with an opening, bundle or purchase price" />
        </div>
        <Section title="Where it is">
          <div className="grid gap-3 md:grid-cols-3">
            {p.groups.map((g) => (
              <Link key={g.key} to={GROUPS[g.key].to} className="rounded-lg bg-surface-2 p-3 hover:bg-surface-2/70" aria-label={`${GROUPS[g.key].label}, ${g.copies} copies`}>
                <div className="flex items-baseline justify-between"><span className="font-medium">{GROUPS[g.key].label}</span><span className="num text-lg font-semibold">{money(g.value)}</span></div>
                <div className="text-xs text-muted">{GROUPS[g.key].note} · {g.copies} cop{g.copies === 1 ? "y" : "ies"}{g.unpriced ? ` · ${g.unpriced} not priced` : ""}</div>
              </Link>))}
          </div>
        </Section>
        <Section title="Tracked vs not tracked">
          <BarList label="Value by origin" format={(v) => money(v)} rows={[
            { name: "From opened boxes", value: p.by_origin.opening }, { name: "From bundles", value: p.by_origin.bundle },
            { name: "Bought one by one", value: p.by_origin.item }, { name: "No record (added by hand)", value: p.by_origin.unlinked }]} />
          <p className="mt-2 text-xs text-muted">Only copies with a link count in the <Link className="text-accent hover:underline" to="/trade/ledger">ledger</Link>. Copies added by hand have no cost and no relation to a purchase.</p>
        </Section>
      </>)}
    </div>);
}
