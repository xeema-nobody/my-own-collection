import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, RefreshCw } from "lucide-react";
import { api, money, type RepriceRow } from "../lib/api";
import { QueryError } from "../components/QueryState";
import ListingPackDrawer from "../components/collection/ListingPackDrawer";
import { Badge, Button, EmptyState, Input, Pagination, Section, Select, Skeleton, Table, THead, Th, Tr, Td } from "../components/ui";

const cents = (s: string) => { const n = Math.round(parseFloat(s.replace(",", ".")) * 100); return Number.isFinite(n) && n > 0 ? n : null; };
const euros = (c: number | null) => (c === null ? "" : (c / 100).toFixed(2));
const key = (r: RepriceRow) => `${r.item_id}:${r.copy ?? 1}:${r.platform}`;

/** Roadmap 6d: listed stacks, market vs asking, suggested = market + markup. Confirm saves the price in the app only. */
export default function Reprice() {
  const qc = useQueryClient();
  const t = useQuery({ queryKey: ["reprice"], queryFn: api.reprice });
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [packIds, setPackIds] = useState<string[]>([]);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["reprice"] }); qc.invalidateQueries({ queryKey: ["alerts"] }); };
  const confirm = useMutation({
    mutationFn: ({ r, price }: { r: RepriceRow; price: number }) => api.repriceConfirm({ item_id: r.item_id, copy: r.copy, platform: r.platform, asking_price: price }),
    onSuccess: refresh });
  const run = useMutation({ mutationFn: api.repriceEvaluate, onSuccess: refresh });
  const [q, setQ] = useState("");
  const [set, setSet] = useState("");
  const [platform, setPlatform] = useState("");
  const [status, setStatus] = useState("");
  const [min, setMin] = useState("");
  const [max, setMax] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(50);
  const all = t.data?.rows ?? [];
  const threshold = t.data?.threshold_pct ?? 5;
  const isBig = (r: RepriceRow) => r.change_pct !== null && Math.abs(r.change_pct) >= threshold;
  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const lo = min ? cents(min) : null, hi = max ? cents(max) : null;
    return all.filter((r) =>
      (!needle || `${r.name ?? ""} ${r.set ?? ""} ${r.number ?? ""}`.toLowerCase().includes(needle)) &&
      (!set || r.set === set) && (!platform || r.platform === platform) &&
      (!status || (status === "big" ? isBig(r) : status === "update" ? r.needs_platform_update : r.market === null)) &&
      (lo === null || (r.asking_price ?? 0) >= lo) && (hi === null || (r.asking_price ?? 0) <= hi));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [all, q, set, platform, status, min, max, threshold]);
  const pages = Math.max(1, Math.ceil(rows.length / size));
  useEffect(() => { if (page > pages) setPage(pages); }, [page, pages]);
  const shown = rows.slice((page - 1) * size, page * size);
  const sets = [...new Set(all.map((r) => r.set).filter((x): x is string => !!x))].sort();
  const platforms = [...new Set(all.map((r) => r.platform))].sort();
  const dirty = !!(q || set || platform || status || min || max);
  const f = <T,>(fn: (v: T) => void) => (v: T) => { fn(v); setPage(1); };
  const value = (r: RepriceRow) => edits[key(r)] ?? euros(r.suggested);

  return (
    <div className="space-y-4">
      <Section title="Reprice listed cards"
        actions={<Button variant="secondary" size="sm" disabled={run.isPending} onClick={() => run.mutate()}><RefreshCw size={12} />Check now</Button>}>
        <p className="mb-3 text-sm text-muted">
          Suggested price = market + {t.data?.markup_pct ?? 10} %. Confirm saves the new asking price here only; nothing is sent to a marketplace.
          Update the platform afterwards ("Update on Vinted" has its own confirm).
        </p>
        <QueryError q={t} label="Reprice table" />
        {t.isLoading && <Skeleton className="h-24" />}
        {t.data && t.data.rows.length === 0 && <EmptyState title="Nothing listed">Cards with status Listed show up here.</EmptyState>}
        {run.data && <p className="mb-2 text-xs text-muted">{run.data.price_moves} new price move(s), {run.data.sold_comps} new sold comp(s) in today's inbox digest.</p>}
        {confirm.isError && <p role="alert" className="mb-2 text-sm text-danger">{(confirm.error as Error).message}</p>}
        {all.length > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Input aria-label="Search" className="w-56" placeholder="Search name, set, number" value={q} onChange={(e) => f(setQ)(e.target.value)} />
            <div className="w-48"><Select aria-label="Set" value={set} onChange={f(setSet)} allLabel="All sets" options={sets.map((v) => ({ value: v, label: v }))} /></div>
            <div className="w-36"><Select aria-label="Platform" value={platform} onChange={f(setPlatform)} allLabel="All platforms" options={platforms.map((v) => ({ value: v, label: v }))} /></div>
            <div className="w-44"><Select aria-label="Status" value={status} onChange={f(setStatus)} allLabel="Any status"
              options={[{ value: "big", label: `Moved ≥ ${threshold}%` }, { value: "update", label: "Needs platform update" }, { value: "noprice", label: "No market price" }]} /></div>
            <Input aria-label="Asking min" className="w-24" inputMode="decimal" placeholder="Min €" value={min} onChange={(e) => f(setMin)(e.target.value)} />
            <Input aria-label="Asking max" className="w-24" inputMode="decimal" placeholder="Max €" value={max} onChange={(e) => f(setMax)(e.target.value)} />
            {dirty && <Button variant="ghost" size="sm" onClick={() => { setQ(""); setSet(""); setPlatform(""); setStatus(""); setMin(""); setMax(""); setPage(1); }}>Clear filters</Button>}
          </div>)}
        {all.length > 0 && rows.length === 0 && <EmptyState title="No match">No listed card matches these filters.</EmptyState>}
        {rows.length > 0 && (
          <Table>
            <THead><Th>Card</Th><Th>Platform</Th><Th>Asking</Th><Th>Market</Th><Th>Change</Th><Th>Suggested</Th><Th>Last sold</Th><Th>{""}</Th></THead>
            <tbody>
              {shown.map((r) => {
                const price = cents(value(r));
                const big = isBig(r);
                return (
                  <Tr key={key(r)}>
                    <Td><Link className="text-accent hover:underline" to={`/cards/${encodeURIComponent(r.card_id)}`}>{r.name}</Link>
                      <div className="text-xs text-muted">{r.set} {r.number}{r.grade_key !== "raw" ? ` · ${r.grade_key}` : ""}{r.quantity > 1 ? ` · copy ${r.copy ?? 1} of ${r.quantity}` : ""}</div></Td>
                    <Td>{r.url ? <a className="text-accent hover:underline" href={r.url} target="_blank" rel="noreferrer">{r.platform}</a> : r.platform}</Td>
                    <Td className="num">{money(r.asking_price, r.currency)}</Td>
                    <Td className="num">{r.market === null ? <span className="text-muted">no price</span> : money(r.market)}</Td>
                    <Td className="num">{r.change_pct === null ? "—" : <span className={big ? "text-warn" : "text-muted"}>{r.change_pct > 0 ? "+" : ""}{r.change_pct}%</span>}</Td>
                    <Td><Input aria-label={`Suggested ${r.name} ${r.platform}${r.quantity > 1 ? ` copy ${r.copy ?? 1}` : ""}`} className="w-24" inputMode="decimal" value={value(r)} placeholder="price"
                      onChange={(e) => setEdits((x) => ({ ...x, [key(r)]: e.target.value }))} /></Td>
                    <Td className="text-xs">{r.last_sold ? <>{money(r.last_sold.price, r.last_sold.currency ?? "EUR")} <span className="text-muted">{r.last_sold.source} {r.last_sold.sold_at}</span>
                      {r.last_sold.condition_unknown && <Badge tone="warn" className="ml-1">condition unknown</Badge>}</> : <span className="text-muted">—</span>}</Td>
                    <Td className="whitespace-nowrap">
                      {r.needs_platform_update && <Badge tone="warn" className="mr-2">update on {r.platform}</Badge>}
                      <Button size="sm" disabled={price === null || price === r.asking_price || confirm.isPending}
                        onClick={() => confirm.mutate({ r, price: price! })}><Check size={12} />Confirm</Button>
                      {r.platform === "vinted" && r.needs_platform_update &&
                        <Button size="sm" variant="secondary" className="ml-2" onClick={() => setPackIds([r.quantity > 1 ? `${r.item_id}#${r.copy ?? 1}` : r.item_id])}>Update on Vinted</Button>}
                    </Td>
                  </Tr>);
              })}
            </tbody>
          </Table>)}
        {rows.length > 0 && <div className="mt-3"><Pagination page={page} pageSize={size} total={rows.length} onPage={setPage} onPageSize={(n) => { setSize(n); setPage(1); }} /></div>}
      </Section>
      <ListingPackDrawer ids={packIds} open={packIds.length > 0} onClose={() => { setPackIds([]); refresh(); }} />
    </div>
  );
}
