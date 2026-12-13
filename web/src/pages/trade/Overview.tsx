import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, money } from "../../lib/api";
import { BarList, EmptyState, Kpi, Section, Skeleton } from "../../components/ui";
import { QueryError } from "../../components/QueryState";
import { usePeriod } from "./period";

const eur = (v: unknown) => money(Math.round(Number(v) * 100));
const rows = (o: Record<string, number>) => Object.entries(o).sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ name, value }));

/** Trade > Overview: what I paid, what I received, how they compare. */
export default function Overview() {
  const { since, until, control } = usePeriod();
  const q = useQuery({ queryKey: ["trade", "report", since ?? "", until ?? ""], queryFn: () => api.tradeReport(since, until) });
  const r = q.data;
  return (
    <div className="space-y-4">
      {control}
      <QueryError q={q} label="Trade report" />
      {!r ? (q.isLoading && <Skeleton className="h-24" />) : (<>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
          <Kpi label="Spent" value={money(r.spent)} hint="paid for owned and sold cards" />
          <Kpi label="Received" value={money(r.received)} hint={`${money(r.received_linked)} from linked sales, ${money(r.received_unlinked)} without a record`} />
          <Kpi label="Net cash" value={money(r.net_cash)} tone={r.net_cash >= 0 ? "ok" : "danger"} hint="received − spent" />
          <Kpi label="Realised profit" value={r.realised == null ? "—" : money(r.realised)} tone={r.realised == null ? undefined : r.realised >= 0 ? "ok" : "danger"} hint="sales with a known cost" />
          <Kpi label="Owned at cost" value={money(r.owned_at_cost)} hint="cost of cards not sold" />
          <Kpi label="Unrecovered" value={money(r.unrecovered)} hint="cost of gifted / removed, and of boxes whose pulls were given away" />
        </div>
        {r.no_cost_count > 0 && <p className="rounded-lg bg-surface-2 px-3 py-2 text-sm" role="status">
          {r.no_cost_count} stack{r.no_cost_count === 1 ? "" : "s"} without a cost are not in these numbers.{" "}
          <Link className="text-accent hover:underline" to="/collection/singles?cost_missing=true">Fix them in Singles</Link></p>}
        {Object.keys(r.currency_other).length > 0 && <p className="text-xs text-muted">Not converted: {Object.entries(r.currency_other).map(([c, v]) => money(v, c)).join(", ")}</p>}
        {r.opened_cost > 0 && <p className="text-xs text-muted">{money(r.opened_cost)} of the spent money is in opened boxes: what its cards bring back is on the <Link className="text-accent hover:underline" to="/trade/ledger?kind=opening">ledger</Link>, not lost.</p>}
        {r.received_unlinked > 0 && <p className="text-xs text-muted">{money(r.received_unlinked)} was received for cards with no cost and no opening or bundle (added by hand): counted as received, outside the ledger.</p>}
        {r.free_count > 0 && <p className="text-xs text-muted">{r.free_count} free / pulled card{r.free_count === 1 ? "" : "s"} are not counted as spent.</p>}
        <Section title="Spent vs received by month">
          {r.by_month.length === 0 ? <EmptyState title="No dated purchases or sales in this period" /> : (
            <div className="h-64" role="img" aria-label="Spent versus received by month">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={r.by_month.map((m) => ({ month: m.month, spent: m.spent / 100, received: m.received / 100 }))}>
                  <CartesianGrid strokeDasharray="3 3" stroke="currentColor" strokeOpacity={0.2} />
                  <XAxis dataKey="month" tick={{ fill: "currentColor", fontSize: 11 }} stroke="currentColor" strokeOpacity={0.3} />
                  <YAxis tick={{ fill: "currentColor", fontSize: 11 }} stroke="currentColor" strokeOpacity={0.3} width={56} tickFormatter={(v) => String(Math.round(v))} />
                  <Tooltip formatter={eur} />
                  <Legend />
                  <Bar dataKey="spent" name="Spent" fill="currentColor" className="text-danger" />
                  <Bar dataKey="received" name="Received" fill="currentColor" className="text-ok" />
                </BarChart>
              </ResponsiveContainer>
            </div>)}
        </Section>
        <div className="grid gap-4 lg:grid-cols-3">
          <Section title="Spent by kind"><BarList label="Spent by kind" rows={rows(r.by_kind)} format={(v) => money(v)} /></Section>
          <Section title="Spent by source"><BarList label="Spent by source" rows={rows(r.by_source)} format={(v) => money(v)} /></Section>
          <Section title="Received by platform"><BarList label="Received by platform" rows={rows(r.by_platform)} format={(v) => money(v)} /></Section>
        </div>
      </>)}
    </div>);
}
