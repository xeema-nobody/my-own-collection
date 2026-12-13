import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, money, type BundleRecord, type CollectionExit } from "../../lib/api";
import { exitDetail, exitNet, exitTotal, groupExits } from "../../lib/exits";
import { exitLabel } from "../../components/collection/RemoveStack";
import { PLATFORMS } from "../../components/collection/platforms";
import { QueryError } from "../../components/QueryState";
import { Link } from "react-router-dom";
import { Badge, Input, Pagination, Section, Select } from "../../components/ui";
import { usePeriod } from "./period";

export function SalesSection() {
  const q = useQuery({ queryKey: ["sales", "report"], queryFn: api.salesReport });
  const r = q.data;
  if (!r) return null;
  const n = (s: string) => r.by_status[s]?.stacks ?? 0;
  const sold = r.sold;
  return (
    <Section title="Sales">
      <div className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
        <div>Published <span className="num font-semibold">{n("listed")}</span> <span className="num text-muted">{money(r.listed_value)}</span></div>
        <div>Sold <span className="num font-semibold">{sold.sales}</span> <span className="num text-muted">{money(sold.revenue)}</span>{(sold.bundles ?? 0) > 0 && <span className="text-muted"> (incl. {sold.bundles} bundle{sold.bundles === 1 ? "" : "s"})</span>}</div>
        {sold.net != null && <div>Received <span className="num font-semibold">{money(sold.net)}</span></div>}
        <div>Fees + shipping <span className="num font-semibold">{money(sold.fees + sold.shipping)}</span></div>
        <div>Realised profit <span className="num font-semibold">{sold.realised == null ? "—" : money(sold.realised)}</span>
          {sold.realised != null && sold.realised_known < sold.sales && <span className="text-muted"> ({sold.realised_known}/{sold.sales} with cost)</span>}</div>
        <div>Avg days to sell <span className="num font-semibold">{sold.avg_days_to_sell ?? "—"}</span></div>
      </div>
      {Object.keys(r.platforms).length > 0 && <ul className="mt-2 text-sm text-muted">
        {Object.entries(r.platforms).map(([p, v]) => <li key={p} className="num">{p}: {v.stacks} stack{v.stacks === 1 ? "" : "s"} · {money(v.value)}</li>)}</ul>}
    </Section>);
}

const REASONS = [{ value: "sold", label: "Sold" }, { value: "gifted", label: "Gifted" }, { value: "removed", label: "Removed" }];
const KINDS = [{ value: "single", label: "Singles" }, { value: "slab", label: "Slabs" }, { value: "sealed", label: "Sealed" }, { value: "other", label: "Others" }];

/** The history with period, reason, platform, kind and name filters, paged by line on the server (a bundle sale is one line). */
export function ExitsSection() {
  const { since, until, control } = usePeriod();
  const [reason, setReason] = useState(""); const [platform, setPlatform] = useState(""); const [kind, setKind] = useState("");
  const [q, setQ] = useState(""); const [page, setPage] = useState(1); const [size, setSize] = useState(25);
  const params = { since, until, reason, platform, kind, q, limit: size, offset: (page - 1) * size };
  const res = useQuery({ queryKey: ["exits", "sold", params], queryFn: () => api.tradeSold(params), placeholderData: keepPreviousData });
  const b = useQuery({ queryKey: ["bundles", "sale"], queryFn: () => api.bundles("sale") });
  const d = res.data;
  const lines = groupExits(d?.items ?? [], b.data ?? []);
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1); };
  const filtered = !!(since || until || reason || platform || kind || q);
  return (
    <Section title="Sold, gifted and removed">
      <div className="mb-3 space-y-2">
        {control}
        <div className="flex flex-wrap items-center gap-2">
          <div className="w-36"><Select aria-label="Reason" value={reason} onChange={reset(setReason)} allLabel="Any reason" options={REASONS} /></div>
          <div className="w-40"><Select aria-label="Platform" value={platform} onChange={reset(setPlatform)} allLabel="Any platform" options={PLATFORMS} /></div>
          <div className="w-36"><Select aria-label="Kind" value={kind} onChange={reset(setKind)} allLabel="All kinds" options={KINDS} /></div>
          <Input aria-label="Search sold" placeholder="Search name" className="w-44" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
        </div>
      </div>
      <QueryError q={res} label="Sold history" />
      {d && lines.length === 0 ? <p className="text-sm text-muted">{filtered ? "No sales match these filters." : "Nothing yet. Use \"Sell / remove\" in a stack's details."}</p> : d && (<>
        <ul className="divide-y divide-line text-sm">
          {lines.map((l) => l.kind === "exit" ? (
            <li key={l.exit.id} className="flex items-baseline justify-between gap-3 py-1.5">
              <span>{l.exit.card?.name ?? l.exit.card_id} <span className="text-muted">{l.exit.card?.set} · ×{l.exit.quantity}{l.exit.note ? ` · ${l.exit.note}` : ""}{exitDetail(l.exit) ? ` · ${exitDetail(l.exit)}` : ""}</span>{" "}
                {(l.exit.origins ?? []).map((o) => <Link key={`${o.kind}:${o.id}`} to={`/trade/ledger?kind=${o.kind}&line=${o.kind}:${encodeURIComponent(o.id)}`} title={`${o.quantity} cop${o.quantity === 1 ? "y" : "ies"} from this ${o.kind}`}><Badge tone="accent">from {o.label ?? o.kind}</Badge></Link>)}</span>
              <span className="num shrink-0 text-muted">{exitLabel(l.exit.reason)}{l.exit.price != null ? ` ${money(l.exit.price, l.exit.currency)}/ea` : ""}{l.exit.platform ? ` · ${l.exit.platform}` : ""}{l.exit.realised != null ? ` · realised ${money(l.exit.realised, l.exit.currency)}` : ""} · {l.exit.date}</span>
            </li>) : <BundleLine key={l.id} rows={l.rows} record={l.record} />)}
        </ul>
        <p className="mt-2 text-sm text-muted num">{d.total_lines} line{d.total_lines === 1 ? "" : "s"} · {d.totals.cards} card{d.totals.cards === 1 ? "" : "s"} · received {money(d.totals.received)}
          {d.totals.realised_known !== 0 ? ` · realised ${money(d.totals.realised_known)}` : ""}{Object.entries(d.totals.currency_other).map(([c, v]) => ` · ${money(v, c)}`).join("")}</p>
        <Pagination page={page} pageSize={size} total={d.total_lines} onPage={setPage} onPageSize={(n) => { setSize(n); setPage(1); }} />
      </>)}
    </Section>);
}

/** One bundle sale: a summary line that opens the members with their final price and realised. */
function BundleLine({ rows, record }: { rows: CollectionExit[]; record?: BundleRecord }) {
  const cur = rows[0].currency;
  const total = record?.total ?? rows.reduce((a, x) => a + (exitTotal(x) ?? 0), 0);
  const cards = rows.reduce((a, x) => a + x.quantity, 0);
  const known = rows.filter((x) => x.realised != null);
  const discount = record?.adjustment;
  const nets = rows.map(exitNet);
  const received = record?.net ?? (nets.every((n) => n != null) ? nets.reduce((a: number, n) => a + (n ?? 0), 0) : null);
  return (
    <li className="py-1.5">
      <details>
        <summary className="flex cursor-pointer items-baseline justify-between gap-3">
          <span><span className="font-medium">Bundle of {rows.length}</span> <span className="text-muted">{cards} card{cards === 1 ? "" : "s"}{record?.note ? ` · ${record.note}` : ""}</span></span>
          <span className="num shrink-0 text-muted">Sold {money(total, cur)}{discount != null && discount !== 0 ? ` · ${discount > 0 ? "discount" : "premium"} ${money(Math.abs(discount), cur)}` : ""}{received != null ? ` · received ${money(received, cur)}` : ""}{rows[0].platform ? ` · ${rows[0].platform}` : ""}{known.length ? ` · realised ${money(known.reduce((a, x) => a + (x.realised ?? 0), 0), cur)}` : ""} · {rows[0].date}</span>
        </summary>
        <ul className="mt-1 space-y-0.5 pl-4 text-muted">
          {rows.map((x) => <li key={x.id} className="flex justify-between gap-3"><span>{x.card?.name ?? x.card_id} ×{x.quantity}{exitDetail(x) ? ` · ${exitDetail(x)}` : ""}</span>
            <span className="num">{money(exitTotal(x), x.currency)}{x.realised != null ? ` · realised ${money(x.realised, x.currency)}` : ""}</span></li>)}
        </ul>
      </details>
    </li>);
}


/** Trade > Sold: the sales numbers and the sold / gifted / removed history (was Settings > Data). */
export default function Sold() {
  return <div className="space-y-4"><SalesSection /><ExitsSection /></div>;
}
