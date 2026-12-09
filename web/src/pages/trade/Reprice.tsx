import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, RefreshCw } from "lucide-react";
import { api, money, type RepriceRow } from "../../lib/api";
import { parseEuros } from "../../lib/money";
import { QueryError } from "../../components/QueryState";
import { fetchedLabel } from "../../components/collection/parts";
import { startVintedRun } from "../../components/collection/PublishQueue";
import ListingPackDrawer from "../../components/collection/ListingPackDrawer";
import { Badge, Button, EmptyState, Input, MoneyInput, Pagination, Section, Select, Skeleton, SortTh, Table, THead, Th, Tr, Td } from "../../components/ui";

const euros = (c: number | null) => (c === null ? "" : (c / 100).toFixed(2));
const key = (r: RepriceRow) => `${r.item_id}:${r.copy ?? 1}:${r.platform}`;

/** The reference price the suggestion is built on (PriceCharting, else the market headline) and its gap to the asking price. */
const ref = (r: RepriceRow) => r.pricecharting?.value ?? r.market;
const delta = (r: RepriceRow) => (r.pricecharting ? r.pc_change_pct ?? null : r.change_pct);

type SortKey = "name" | "platform" | "asking" | "market" | "avg" | "change" | "suggested" | "fetched" | "sold";
const SORT_VAL: Record<SortKey, (r: RepriceRow) => string | number | null> = {
  name: (r) => (r.name ?? "").toLowerCase(), platform: (r) => r.platform, asking: (r) => r.asking_price, market: (r) => ref(r),
  avg: (r) => r.sold_avg?.avg ?? null, change: (r) => delta(r), suggested: (r) => r.suggested,
  fetched: (r) => r.fetched ?? null,
  sold: (r) => r.last_sold?.price_base ?? null };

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
  // "Update all on Vinted": only listings that were confirmed here (flagged) and already have a Vinted link; the extension
  // then updates them one by one, ~10 s apart, in one tab it closes at the end.
  const [armed, setArmed] = useState(false);
  const pending = (t.data?.rows ?? []).filter((r) => r.platform === "vinted" && r.needs_platform_update && r.url);
  const updateAll = useMutation({
    mutationFn: async () => {
      const ids = pending.map((r) => (r.quantity > 1 ? `${r.item_id}#${r.copy ?? 1}` : r.item_id));
      const pack = await api.listingPack({ ids, platform: "vinted", strategy: "market", pct: 0 });
      const res = await api.publishConfirm(pack.items.filter((p) => p.price != null).map((p) => ({ item_id: p.item_id, title: p.title, description: p.description, price: p.price!, currency: p.currency,
        condition: p.vinted_condition, parcel: p.vinted_parcel })));
      const busy = (await api.publishQueue(["publishing"])).length > 0;   // a running tab takes the new entries itself
      const opened = res.results.some((x) => x.ok) && !busy ? startVintedRun() : true;
      return { queued: res.results.filter((x) => x.ok).length, failed: res.results.filter((x) => !x.ok).length, opened };
    },
    onSuccess: () => { setArmed(false); qc.invalidateQueries({ queryKey: ["publish-queue"] }); } });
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
  const isBig = (r: RepriceRow) => { const d = delta(r); return d !== null && Math.abs(d) >= threshold; };
  const rows = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const lo = min ? parseEuros(min, { positive: true }) : null, hi = max ? parseEuros(max, { positive: true }) : null;
    return all.filter((r) =>
      (!needle || `${r.name ?? ""} ${r.set ?? ""} ${r.number ?? ""}`.toLowerCase().includes(needle)) &&
      (!set || r.set === set) && (!platform || r.platform === platform) &&
      (!status || (status === "big" ? isBig(r) : status === "update" ? r.needs_platform_update : r.market === null)) &&
      (lo === null || (r.asking_price ?? 0) >= lo) && (hi === null || (r.asking_price ?? 0) <= hi));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [all, q, set, platform, status, min, max, threshold]);
  const [sort, setSort] = useState<{ by: SortKey; dir: "asc" | "desc" } | null>(null);
  const sortBy = (by: SortKey) => { setSort((s) => (s?.by === by ? { by, dir: s.dir === "asc" ? "desc" : "asc" } : { by, dir: by === "name" || by === "platform" ? "asc" : "desc" })); setPage(1); };
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const val = SORT_VAL[sort.by], m = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = val(a), y = val(b);
      if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;   // no value always last
      return (x < y ? -1 : x > y ? 1 : 0) * m;
    });
  }, [rows, sort]);
  const pages = Math.max(1, Math.ceil(rows.length / size));
  useEffect(() => { if (page > pages) setPage(pages); }, [page, pages]);
  const shown = sorted.slice((page - 1) * size, page * size);
  const sets = [...new Set(all.map((r) => r.set).filter((x): x is string => !!x))].sort();
  const platforms = [...new Set(all.map((r) => r.platform))].sort();
  const dirty = !!(q || set || platform || status || min || max);
  const f = <T,>(fn: (v: T) => void) => (v: T) => { fn(v); setPage(1); };
  const value = (r: RepriceRow) => edits[key(r)] ?? euros(r.suggested);

  return (
    <div className="space-y-4">
      <Section title="Reprice listed cards"
        actions={<div className="flex items-center gap-2">
          {armed
            ? <>
                <span className="text-xs text-muted">Update {pending.length} on Vinted, one by one ~10 s apart?</span>
                <Button size="sm" disabled={updateAll.isPending} onClick={() => updateAll.mutate()}>Yes, update</Button>
                <Button size="sm" variant="ghost" onClick={() => setArmed(false)}>Cancel</Button></>
            : <Button variant="secondary" size="sm" disabled={pending.length === 0 || updateAll.isPending} onClick={() => setArmed(true)}
                title="Updates the confirmed prices on Vinted, one by one">Update all on Vinted ({pending.length})</Button>}
          <Button variant="secondary" size="sm" disabled={run.isPending} onClick={() => run.mutate()}><RefreshCw size={12} />Check now</Button></div>}>
        <p className="mb-3 text-sm text-muted">
          Suggested price = PriceCharting + {t.data?.markup_pct ?? 10} % (market if PriceCharting has none; ≈ = base print price, no price for this variant). Market = that reference price (a smaller "market" line appears when the headline market differs). Δ = it vs your asking price; inbox alerts still follow the market headline. Confirm saves the new asking price here only; nothing is sent to a marketplace.
          Update the platform afterwards ("Update on Vinted" has its own confirm).
        </p>
        <QueryError q={t} label="Reprice table" />
        {t.isLoading && <Skeleton className="h-24" />}
        {t.data && t.data.rows.length === 0 && <EmptyState title="Nothing listed">Cards with status Listed show up here.</EmptyState>}
        {run.data && <p className="mb-2 text-xs text-muted">{run.data.price_moves} new price move(s), {run.data.sold_comps} new sold comp(s) in today's inbox digest.</p>}
        {updateAll.data && <p role="status" className="mb-2 text-xs text-muted">{updateAll.data.queued} queued for Vinted{updateAll.data.failed ? `, ${updateAll.data.failed} refused` : ""}.
          {updateAll.data.opened ? " The Vinted tab updates them one by one and closes itself at the end." : " The browser blocked the Vinted tab: allow pop-ups, then press Publish waiting in the Vinted queue."}</p>}
        {updateAll.isError && <p role="alert" className="mb-2 text-sm text-danger">{(updateAll.error as Error).message}</p>}
        {confirm.isError && <p role="alert" className="mb-2 text-sm text-danger">{(confirm.error as Error).message}</p>}
        {all.length > 0 && (
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <Input aria-label="Search" className="w-56" placeholder="Search name, set, number" value={q} onChange={(e) => f(setQ)(e.target.value)} />
            <div className="w-48"><Select aria-label="Set" value={set} onChange={f(setSet)} allLabel="All sets" options={sets.map((v) => ({ value: v, label: v }))} /></div>
            <div className="w-36"><Select aria-label="Platform" value={platform} onChange={f(setPlatform)} allLabel="All platforms" options={platforms.map((v) => ({ value: v, label: v }))} /></div>
            <div className="w-44"><Select aria-label="Status" value={status} onChange={f(setStatus)} allLabel="Any status"
              options={[{ value: "big", label: `Moved ≥ ${threshold}%` }, { value: "update", label: "Needs platform update" }, { value: "noprice", label: "No market price" }]} /></div>
            <div className="w-24"><MoneyInput aria-label="Asking min" placeholder="Min €" value={min} onChange={f(setMin)} /></div>
            <div className="w-24"><MoneyInput aria-label="Asking max" placeholder="Max €" value={max} onChange={f(setMax)} /></div>
            {dirty && <Button variant="ghost" size="sm" onClick={() => { setQ(""); setSet(""); setPlatform(""); setStatus(""); setMin(""); setMax(""); setPage(1); }}>Clear filters</Button>}
          </div>)}
        {all.length > 0 && rows.length === 0 && <EmptyState title="No match">No listed card matches these filters.</EmptyState>}
        {rows.length > 0 && (
          <Table>
            <THead>
              {([["name", "Card"], ["platform", "Platform"], ["asking", "Asking", true], ["market", "Market", true], ["avg", "Sold avg", true], ["change", "Δ vs asking", true], ["fetched", "Fetched"], ["suggested", "Suggested"], ["sold", "Last sold"]] as [SortKey, string, boolean?][]).map(([k, label, num]) =>
                <SortTh key={k} label={label} num={num} active={sort?.by === k} dir={sort?.dir ?? "asc"} onSort={() => sortBy(k)} />)}
              <Th>{""}</Th></THead>
            <tbody>
              {shown.map((r) => {
                const price = parseEuros(value(r), { positive: true });
                const big = isBig(r);
                return (
                  <Tr key={key(r)}>
                    <Td><Link className="text-accent hover:underline" to={`/cards/${encodeURIComponent(r.card_id)}`}>{r.name}</Link>
                      <div className="text-xs text-muted">{r.set} {r.number}{r.grade_key !== "raw" ? ` · ${r.grade_key}` : ""}{r.quantity > 1 ? ` · copy ${r.copy ?? 1} of ${r.quantity}` : ""}</div></Td>
                    <Td>{r.url ? <a className="text-accent hover:underline" href={r.url} target="_blank" rel="noreferrer">{r.platform}</a> : r.platform}</Td>
                    <Td num>{money(r.asking_price, r.currency)}</Td>
                    <Td num className="whitespace-nowrap">{ref(r) === null ? <span className="text-muted">no price</span>
                      : <>{r.pricecharting?.estimated ? "≈ " : ""}{money(ref(r)!)}
                        {r.pricecharting && r.market !== null && r.market !== r.pricecharting.value &&
                          <div className="text-xs text-muted" title="Headline market price (another source)">market {money(r.market)}</div>}</>}</Td>
                    <Td num className="whitespace-nowrap">{r.sold_avg ? <>{money(r.sold_avg.avg)} <span className="text-xs text-muted" title="Newest sold comps averaged">({r.sold_avg.n})</span></> : <span className="text-muted">—</span>}</Td>
                    <Td num>{delta(r) === null ? "—" : <span className={big ? "text-warn" : "text-muted"}>{delta(r)! > 0 ? "+" : ""}{delta(r)}%</span>}</Td>
                    <Td className="whitespace-nowrap text-xs text-muted" title="When the price behind Market was last fetched">{r.fetched ? fetchedLabel({ fetched_at: r.fetched.includes("T") ? r.fetched : null, observed_on: r.fetched.includes("T") ? null : r.fetched }) : "—"}</Td>
                    <Td><MoneyInput aria-label={`Suggested ${r.name} ${r.platform}${r.quantity > 1 ? ` copy ${r.copy ?? 1}` : ""}`} className="w-24" value={value(r)} placeholder="price"
                      onChange={(v) => setEdits((x) => ({ ...x, [key(r)]: v }))} /></Td>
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
