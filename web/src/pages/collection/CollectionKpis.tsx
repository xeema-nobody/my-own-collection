import type { UseMutationResult } from "@tanstack/react-query";
import { money } from "../../lib/api";
import FetcherBadge from "../../components/FetcherBadge";
import { Button, Card, Kpi } from "../../components/ui";

/** The summary tiles over a collection list (selling stock vs own, per kind), the "P/L counts only stacks with a cost" note and the slabs warning. */
export default function CollectionKpis({ kind, title, kindS, cardView, own, running, fetchMissing, onShowNoCost }: {
  kind: string; title: string; kindS: any; cardView: boolean; own: boolean; running: boolean; fetchMissing: UseMutationResult<any, Error, void>; onShowNoCost: () => void;
}) {
  return (<>
      {cardView && !own && <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        <Kpi label={`${title} (selling)`} value={kindS?.units ?? 0} hint={`${kindS?.stacks ?? 0} stacks`} />
        <Kpi label={`${title} stock value`} value={money(kindS?.value)} />
        <Kpi label="Cost" value={money(kindS?.cost)} hint={kindS?.cost_missing > 0 ? `${kindS.cost_missing} stack${kindS.cost_missing === 1 ? "" : "s"} without cost` : undefined} />
        <Kpi label="P/L" value={kindS?.pl == null ? "—" : money(kindS.pl)} tone={kindS?.pl == null ? undefined : kindS.pl >= 0 ? "ok" : "danger"}
          hint={kindS?.pl != null && kindS.cost_basis_cost ? `${kindS.pl >= 0 ? "+" : ""}${((kindS.pl / kindS.cost_basis_cost) * 100).toFixed(1)}% of cost` : undefined} />
        <Kpi label="P/L excl. pulled" value={kindS?.pl_ex_pulled == null ? "—" : money(kindS.pl_ex_pulled)} tone={kindS?.pl_ex_pulled == null ? undefined : kindS.pl_ex_pulled >= 0 ? "ok" : "danger"}
          hint={kindS?.pl_ex_pulled != null && kindS.cost_basis_cost_ex_pulled ? `${kindS.pl_ex_pulled >= 0 ? "+" : ""}${((kindS.pl_ex_pulled / kindS.cost_basis_cost_ex_pulled) * 100).toFixed(1)}% of cost` : undefined} />
        <Kpi label="Needs price / estimated" value={`${kindS?.needs_price ?? 0} / ${kindS?.estimated ?? 0}`} />
      </div>}
      {cardView && !own && <div className="grid grid-cols-2 gap-3 md:grid-cols-3" aria-label="Published">
        <Kpi label={`${title} published`} value={kindS?.listed_units ?? 0} hint={`of ${kindS?.units ?? 0} · ${kindS?.listed_stacks ?? 0} stacks`} />
        <Kpi label="Published market value" value={money(kindS?.listed_market ?? 0)} hint={kindS?.value ? `of ${money(kindS.value)} stock value` : undefined} />
        <Kpi label="Published asking (Vinted)" value={money(kindS?.listed_asking ?? 0)}
          hint={kindS?.listed_market ? `${kindS.listed_asking >= kindS.listed_market ? "+" : ""}${(((kindS.listed_asking - kindS.listed_market) / kindS.listed_market) * 100).toFixed(1)}% vs market` : undefined} />
      </div>}
      {!(cardView && !own) && <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label={`${title} value`} value={money(kindS?.value)} hint={kindS?.unpriced > 0 ? `${kindS.unpriced} stack${kindS.unpriced === 1 ? "" : "s"} without a price` : own ? "not part of the selling stock" : kind === "sealed" || kind === "other" ? "not part of the card Value" : undefined} />
        <Kpi label={`${title} cost`} value={money(kindS?.cost)} hint={kindS?.cost_missing > 0 ? `${kindS.cost_missing} stack${kindS.cost_missing === 1 ? "" : "s"} without cost` : undefined} />
        <Kpi label="Units" value={kindS?.units ?? 0} />
        <Kpi label="Stacks" value={kindS?.stacks ?? 0} />
      </div>}
      {cardView && !own && kindS?.cost_missing > 0 && <p className="text-xs text-muted">P/L counts only stacks with a cost.{" "}
        <button type="button" className="text-accent hover:underline" onClick={onShowNoCost}>Show the {kindS.cost_missing} without cost</button> to fix them in bulk.</p>}
      {kind === "slabs" && !own && kindS?.needs_price > 0 && <Card className="border-l-2 border-warn text-sm">
        <p>{kindS.needs_price} graded stack{kindS.needs_price === 1 ? "" : "s"} without a graded price {kindS.needs_price === 1 ? "is" : "are"} not counted in Value or P/L
          (their raw copies would add about {money(kindS.ref_raw_value)}).</p>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <Button disabled={running || fetchMissing.isPending} onClick={() => fetchMissing.mutate()}>Fetch missing prices</Button>
          <FetcherBadge />
          {fetchMissing.error && <span className="text-danger">{String((fetchMissing.error as Error).message)}</span>}</div>
      </Card>}
  </>);
}
