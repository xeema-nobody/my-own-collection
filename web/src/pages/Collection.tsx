import { Fragment, useRef, useState } from "react";
import { parseEuros } from "../lib/money";
import { Link } from "react-router-dom";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, ChevronRight, ScanLine, TriangleAlert } from "lucide-react";
import { api, money, ago } from "../lib/api";
import AcquiredForm, { ACQ_TYPES, AcqBadge, acqLabel } from "../components/AcquiredForm";
import { QueryError } from "../components/QueryState";
import SourceCompare from "../components/SourceCompare";
import BulkFetch, { fetchErrorText } from "../components/BulkFetch";
import FetcherBadge from "../components/FetcherBadge";
import PhoneLink from "../components/scan/PhoneLink";
import ScanSession from "../components/scan/ScanSession";
import Filters from "../components/collection/Filters";
import Grid from "../components/collection/Grid";
import PresetBar from "../components/collection/PresetBar";
import { FetchedCell, Value, detail, whyEstimated } from "../components/collection/parts";
import { useUrlState } from "../lib/urlState";
import { useStoredState } from "../lib/storedState";
import OwnershipSwitch from "../components/OwnershipSwitch";
import { BulkMoveOwnership, MoveOwnership } from "../components/MoveOwnership";
import { BulkMoveToPlace } from "../components/MoveToPlace";
import PlaceChips from "../components/PlaceChips";
import OwnedBadge from "../components/OwnedBadge";
import { groupOf } from "../lib/place";
import type { OwnershipScope } from "../lib/ownership";
import { BUILTIN_PRESETS, COLLECTION_DEFAULTS, DEFAULT_DESC, PRESET_KEYS, activeFilterCount, toApiQuery } from "../lib/collectionList";
import { BestNet, GRADE_KEYS, GradeCellView, GradingLines } from "../components/collection/GradingColumns";
import ValueChart from "../components/ValueChart";
import { usePriceFetchJob } from "../lib/fetchJob";
import BundleSale from "../components/collection/BundleSale";
import SoldHistory from "../components/collection/SoldHistory";
import BundlePurchase from "../components/collection/BundlePurchase";
import { useGame } from "../lib/game";
import BulkRemoveDrawer from "../components/BulkRemoveDrawer";
import ListingPackDrawer from "../components/collection/ListingPackDrawer";
import RemoveStack from "../components/collection/RemoveStack";
import MoveToDeck from "../components/collection/MoveToDeck";
import OpenProduct from "../components/collection/OpenProduct";
import SalePanel, { SaleBadge } from "../components/collection/SalePanel";
import PhotosPanel from "../components/collection/PhotosPanel";
import AddSealed from "../components/collection/AddSealed";
import AddOther from "../components/collection/AddOther";
import MysteryPanel from "../components/collection/MysteryPanel";
import { Badge, Button, Card, Checkbox, Drawer, EmptyState, Input, Kpi, Pagination, SegmentedControl, Select, Skeleton, SortTh, Table, THead, Td, Th, Tr, ViewToggle, VIEWS } from "../components/ui";

const COLS: { key: string; label: string; num?: boolean }[] = [
  { key: "name", label: "Card" }, { key: "set", label: "Set" }, { key: "", label: "Details" },
  { key: "qty", label: "Qty", num: true }, { key: "place", label: "Place" }, { key: "value", label: "Value", num: true },
  { key: "cost", label: "Cost", num: true }, { key: "pl", label: "P/L", num: true },
];
const fmtAcq = (a: any) => a ? `${acqLabel(a.type)} · ${a.price == null ? "no price" : money(a.price, a.currency)}${a.date ? ` · ${a.date}` : ""}${a.source ? ` · ${a.source}` : ""}` : "nothing";

/** Edit cost + acquisition of one stack, with the edit log (each row can be restored). */
function CostSection({ i }: { i: any }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const hist = useQuery({ queryKey: ["stack-history", i.id], queryFn: () => api.stackHistory(i.id) });
  const done = () => { qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["stack-history", i.id] }); };
  const save = useMutation({ mutationFn: (acquired: any) => api.patchStack(i.id, { acquired }), onSuccess: () => { done(); setOpen(false); } });
  const restore = useMutation({ mutationFn: (eid: string) => api.restoreEdit(i.id, eid), onSuccess: done });
  const a = i.acquired;
  return (
    <section className="space-y-2 border-t border-line pt-3 text-sm" aria-label="Cost and acquisition">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">Cost &amp; acquisition</h3>
        <Button variant="secondary" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Cancel" : "Edit cost"}</Button>
      </div>
      <div className="text-muted">{a ? <>{fmtAcq(a)} <span className="num">(×{i.quantity} = {money(i.cost)})</span>{a.bundle_id && <> <Badge tone="accent" title="This cost is this item's share of one bundle price">Bundle</Badge></>}</> : "No cost recorded."}</div>
      {open && <AcquiredForm key={`${i.id}-${JSON.stringify(a)}`} initial={a} qty={i.quantity} busy={save.isPending} onSubmit={(p) => save.mutate(p)} />}
      {save.error && <div role="alert" className="text-danger">{String((save.error as Error).message)}</div>}
      {(hist.data?.length ?? 0) > 0 && <details className="text-xs text-muted">
        <summary className="cursor-pointer">Edit history ({hist.data!.length})</summary>
        <ul className="mt-1 divide-y divide-line">
          {hist.data!.map((e) => <li key={e.id} className="flex flex-wrap items-center gap-2 py-1">
            <span className="w-16">{ago(e.at)}</span><Badge>{e.action}</Badge>
            <span className="min-w-0 flex-1">{fmtAcq(e.before)} → {fmtAcq(e.after)}</span>
            <Button variant="ghost" size="sm" disabled={restore.isPending} aria-label={`Restore previous value from ${e.action} ${ago(e.at)}`} onClick={() => restore.mutate(e.id)}>Restore previous</Button>
          </li>)}
        </ul></details>}
    </section>);
}

function Details({ i, onGone, onPublish }: { i: any; onGone?: () => void; onPublish?: (id: string) => void }) {
  const why = whyEstimated(i);
  // Others and non-Pokémon sealed carry a typed price; there is nothing to scrape or match for them
  const manualSealed = i.card?.kind === "sealed" && !!i.card?.tcg && i.card.tcg !== "pokemon";
  const qc = useQueryClient();
  const fetchStack = useMutation({ mutationFn: () => api.fetchPrices({ mode: "stack", stack_id: i.id }),
    onSettled: () => qc.invalidateQueries({ queryKey: ["jobs"] }) });
  return (
    <div className="space-y-4">
      <div className="flex gap-4">
        {i.card?.images?.small && <img src={i.card.images.small} alt="" className="h-36 rounded" />}
        <div className="space-y-1 text-sm">
          <div className="text-muted">{i.card?.set?.name}{i.card?.kind === "sealed" ? "" : ` #${i.card?.number}`} · {detail(i)} · ×{i.quantity}</div>
          <div className="num">Value <span className="text-lg font-semibold">{i.needs_price ? "not priced" : money(i.value)}</span>
            {i.source && <span className="text-muted"> · {i.source}{i.thin && i.sample_size ? ` · only ${i.sample_size} sold` : ""}</span>}</div>
          <div className="num text-muted">Cost {money(i.cost)}{i.pl != null && <> · P/L <span className={i.pl >= 0 ? "text-ok" : "text-danger"}>{money(i.pl)}</span></>}</div>
          {i.needs_price && i.ref_raw_value != null && <div className="text-muted">Raw copy ≈ {money(i.ref_raw_value)}, not counted.</div>}
          {why && <div className="flex items-start gap-1 text-warn"><TriangleAlert size={14} className="mt-0.5 shrink-0" />{why}</div>}
          <div className="flex gap-2 pt-1">
            {!manualSealed && <Link to={`/cards/${encodeURIComponent(i.card_id)}`}><Button variant="secondary" size="sm">{i.card?.kind === "sealed" ? "Open product (prices, matches)" : "Open card"}</Button></Link>}
            <Link to={`/alerts?stack=${i.id}`}><Button variant="secondary" size="sm"><Bell size={12} />Create alert</Button></Link>
            {!manualSealed && <Button variant="secondary" size="sm" disabled={fetchStack.isPending} onClick={() => fetchStack.mutate()}>Fetch prices for this stack</Button>}
          </div>
          {fetchStack.error && <div className="text-danger">{fetchErrorText(fetchStack.error)}</div>}
          {fetchStack.isSuccess && <div className="text-muted">Fetch started: progress shows at the top of the page.</div>}
        </div>
      </div>
      {i.grade_upside && <GradingLines u={i.grade_upside} />}
      {(i.card?.kind === "other" || manualSealed) && <UnitPrice i={i} />}
      <CostSection i={i} />
      <section className="space-y-1 border-t border-line pt-3 text-sm" aria-label="Places"><h3 className="font-medium">Where</h3><PlaceChips i={i} max={6} /><div><OwnedBadge i={i} /></div></section>
      {i.ownership === "own"
        ? <p className="rounded border border-line p-3 text-sm text-muted"><Badge tone="accent">Own</Badge> Part of your own collection: it cannot be put on a sale list, published or packed. Move it to Selling first.</p>
        : <SalePanel key={i.id} id={i.id} sale={i.sale} quantity={i.quantity} name={i.card?.name ?? "card"} onPublish={onPublish} />}
      <PhotosPanel key={`photos-${i.id}`} id={i.id} graded={!!i.grading} quantity={i.quantity} />
      {i.card?.kind === "sealed" && <OpenProduct id={i.id} quantity={i.quantity} name={i.card?.name ?? "product"}
        setId={i.card?.set?.ref_id} setName={i.card?.set?.name} language={i.language ?? "en"} onDone={onGone} />}
      {!i.grading && i.card?.kind !== "sealed" && (i.sale?.status ?? "none") === "none" && <MoveToDeck id={i.id} quantity={i.quantity} name={i.card?.name ?? "card"} onDone={onGone} />}
      <MoveOwnership kind="collection" id={i.id} quantity={i.quantity} ownership={i.ownership ?? "selling"} name={i.card?.name ?? "card"} onDone={onGone} />
      <SoldHistory cardId={i.card_id} />
      <RemoveStack id={i.id} quantity={i.quantity} name={i.card?.name ?? "card"} cost={i.cost} own={i.ownership === "own"} onDone={onGone} />
      <SourceCompare row={i} />
    </div>);
}

function UnitPrice({ i }: { i: any }) {
  const qc = useQueryClient();
  const [v, setV] = useState(i.value != null ? String(i.value / i.quantity / 100) : "");
  const save = useMutation({ mutationFn: () => api.setUnitPrice(i.id, parseEuros(v)!),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["collection"] }) });
  const ok = v.trim() !== "" && Number.isFinite(Number(v.replace(",", "."))) && Number(v.replace(",", ".")) >= 0;
  return (
    <section className="space-y-1 border-t border-line pt-3 text-sm" aria-label="Price"><h3 className="font-medium">Price per unit</h3>
      <div className="flex items-end gap-2"><div className="w-32"><Input aria-label="Unit price (€)" inputMode="decimal" value={v} onChange={(e) => setV(e.target.value)} /></div>
        <Button size="sm" disabled={!ok || save.isPending} onClick={() => save.mutate()}>Save price</Button></div>
      <p className="text-xs text-muted">You set this price; it is used for the value of every unit of this item.</p>
      {save.error && <p role="alert" className="text-danger">{String((save.error as Error).message)}</p>}
    </section>);
}

export type ListKind = "slabs" | "singles" | "sealed" | "other";
const TITLES: Record<ListKind, string> = { slabs: "Slabs", singles: "Singles", sealed: "Sealed", other: "Others" };
const SUMMARY_KEY: Record<ListKind, string> = { slabs: "slabs", singles: "singles", sealed: "sealed", other: "other" };

/** One inventory kind (Step 10D): slabs (graded), singles (raw), sealed products or other manual items. */
export default function Collection({ kind = "singles" }: { kind?: ListKind }) {
  const qc = useQueryClient();
  const { game } = useGame();
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [bulkOpen, setBulkOpen] = useState(false);
  const [phoneOpen, setPhoneOpen] = useState(false);
  const [sealedOpen, setSealedOpen] = useState(false);
  const [otherOpen, setOtherOpen] = useState(false);
  const [view, setView] = useStoredState("collection.view", "table", VIEWS);
  const [f, set] = useUrlState(COLLECTION_DEFAULTS);
  const [sel, setSel] = useState<any>(null);
  // lists change little between visits: serve the cached page instantly and refresh quietly in the background
  const cached = { staleTime: 60_000, gcTime: 30 * 60_000 };
  const sum = useQuery({ queryKey: ["collection", "summary"], queryFn: api.collectionSummary, ...cached });
  const sealedView = kind === "sealed";
  const otherView = kind === "other";
  const cardView = kind === "slabs" || kind === "singles";
  const facets = useQuery({ queryKey: ["collection", "facets", kind, f.ownership], queryFn: () => api.collectionFacets(kind, f.ownership), ...cached });
  const singles = kind === "singles";
  const showGrading = singles && view !== "grid";   // grading columns are always on for Singles (table view)
  const query = toApiQuery(f, kind, showGrading);
  const list = useQuery({ queryKey: ["collection", "list", query], queryFn: () => api.collection(query), placeholderData: keepPreviousData, ...cached });
  const s = sum.data;
  const kindS = (f.ownership === "own" ? s?.own : s)?.[SUMMARY_KEY[kind]];
  const { running } = usePriceFetchJob(() => qc.invalidateQueries({ queryKey: ["collection"] }));
  const fetchMissing = useMutation({ mutationFn: () => api.fetchPrices({ missing: true }),
    onSettled: () => qc.invalidateQueries({ queryKey: ["jobs"] }) });
  const bulk = useMutation({ mutationFn: (acquired: any) => api.bulkAcquired([...picked], acquired),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["stack-history"] }); } });
  // card id + copies of every picked stack, kept as they are picked so a selection can span pages
  const info = useRef(new Map<string, { card_id: string; quantity: number; ownership?: string; name: string; manual: boolean }>());
  const remember = (x: any) => info.current.set(x.id, { card_id: x.card_id, quantity: x.quantity, ownership: x.ownership, name: `${x.card?.name ?? "Card"} · ${detail(x)}`,
    manual: x.card?.kind === "other" || (x.card?.kind === "sealed" && game !== "pokemon") });
  const pickedIds = [...picked];
  const pickedCards = [...new Set(pickedIds.map((id) => info.current.get(id)?.card_id).filter(Boolean) as string[])];
  const anyOwnPicked = pickedIds.some((id) => info.current.get(id)?.ownership === "own");
  const pickedCopies = pickedIds.reduce((n, id) => n + (info.current.get(id)?.quantity ?? 0), 0);
  const [removeOpen, setRemoveOpen] = useState(false);
  const [bundleSaleOpen, setBundleSaleOpen] = useState(false);
  const [bundleBuyOpen, setBundleBuyOpen] = useState(false);
  const [packOpen, setPackOpen] = useState(false);
  const [packIds, setPackIds] = useState<string[]>([]);
  const fetchPicked = useMutation({ mutationFn: () => api.fetchPrices({ cards: pickedCards }),
    onSettled: () => qc.invalidateQueries({ queryKey: ["jobs"] }) });
  const dirty = activeFilterCount(f) > 0;
  const dir: "asc" | "desc" = f.order ? (f.order as "asc" | "desc") : DEFAULT_DESC.includes(f.sort) ? "desc" : "asc";
  const sort = (key: string) => key && set(f.sort === key ? { order: dir === "desc" ? "asc" : "desc" } : { sort: key, order: "" });
  const t = list.data?.totals;
  const gd = list.data?.grading;
  const gradeCompany = gd?.company ?? (f.grade_company || "PSA");
  const extraCols = (showGrading ? GRADE_KEYS.length + 1 : 0) + (singles ? 1 : 0);   // grading columns + Fetched
  // Singles: no Details column (a stack of several copies has no single condition / variant; the drawer has it), plus Published
  const cols = singles ? [...COLS.filter((c) => c.label !== "Details").flatMap((c) => c.key === "value" ? [{ key: "published", label: "Published" }, c] : [c])] : COLS;
  const items: any[] = list.data?.items ?? [];
  const cur = sel ? items.find((x) => x.id === sel.id) ?? sel : null;  // refreshed row after an edit
  const allOnPage = items.length > 0 && items.every((x) => picked.has(x.id));
  items.forEach(remember);
  const toggle = (id: string) => setPicked((p) => { const n = new Set(p); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const togglePage = () => setPicked((p) => { const n = new Set(p); items.forEach((x) => allOnPage ? n.delete(x.id) : n.add(x.id)); return n; });

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{TITLES[kind]}</h1>
        <div className="flex items-center gap-3">
          <OwnershipSwitch value={f.ownership as OwnershipScope} onChange={(v) => { setPicked(new Set()); set({ ownership: v, page: "1" }); }} />
          {sealedView && <Button size="sm" onClick={() => setSealedOpen(true)}>Add sealed product</Button>}
          {otherView && <Button size="sm" onClick={() => setOtherOpen(true)}>Add item</Button>}
          {cardView && <Link to="/"><Button size="sm">Add cards</Button></Link>}
          {cardView && <Button variant="secondary" size="sm" onClick={() => setPhoneOpen(true)}><ScanLine size={14} />Add by scanning</Button>}
        </div>
      </div>
      <AddSealed open={sealedOpen} onClose={() => setSealedOpen(false)} />
      <AddOther open={otherOpen} onClose={() => setOtherOpen(false)} />
      {otherView && f.ownership !== "own" && <MysteryPanel />}
      <Drawer open={phoneOpen} onClose={() => setPhoneOpen(false)} title="Add by scanning"><div className="space-y-5"><ScanSession /><PhoneLink /></div></Drawer>
      <QueryError q={sum} label="Summary" />
      {sum.isLoading && <div className="grid grid-cols-2 gap-3 md:grid-cols-5">{[0, 1, 2, 3, 4].map((n) => <Skeleton key={n} className="h-20" />)}</div>}
      {s && cardView && f.ownership !== "own" && <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
        <Kpi label={`${TITLES[kind]} (selling)`} value={kindS?.units ?? 0} hint={`${kindS?.stacks ?? 0} stacks`} />
        <Kpi label={`${TITLES[kind]} stock value`} value={money(kindS?.value)} />
        <Kpi label="Cost" value={money(kindS?.cost)} hint={kindS?.cost_missing > 0 ? `${kindS.cost_missing} stack${kindS.cost_missing === 1 ? "" : "s"} without cost` : undefined} />
        <Kpi label="P/L" value={kindS?.pl == null ? "—" : money(kindS.pl)} tone={kindS?.pl == null ? undefined : kindS.pl >= 0 ? "ok" : "danger"}
          hint={kindS?.pl != null && kindS.cost_basis_cost ? `${kindS.pl >= 0 ? "+" : ""}${((kindS.pl / kindS.cost_basis_cost) * 100).toFixed(1)}% of cost` : undefined} />
        <Kpi label="P/L excl. pulled" value={kindS?.pl_ex_pulled == null ? "—" : money(kindS.pl_ex_pulled)} tone={kindS?.pl_ex_pulled == null ? undefined : kindS.pl_ex_pulled >= 0 ? "ok" : "danger"}
          hint={kindS?.pl_ex_pulled != null && kindS.cost_basis_cost_ex_pulled ? `${kindS.pl_ex_pulled >= 0 ? "+" : ""}${((kindS.pl_ex_pulled / kindS.cost_basis_cost_ex_pulled) * 100).toFixed(1)}% of cost` : undefined} />
        <Kpi label="Needs price / estimated" value={`${kindS?.needs_price ?? 0} / ${kindS?.estimated ?? 0}`} />
      </div>}
      {s && !(cardView && f.ownership !== "own") && <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label={`${TITLES[kind]} value`} value={money(kindS?.value)} hint={kindS?.unpriced > 0 ? `${kindS.unpriced} stack${kindS.unpriced === 1 ? "" : "s"} without a price` : f.ownership === "own" ? "not part of the selling stock" : kind === "sealed" || otherView ? "not part of the card Value" : undefined} />
        <Kpi label={`${TITLES[kind]} cost`} value={money(kindS?.cost)} hint={kindS?.cost_missing > 0 ? `${kindS.cost_missing} stack${kindS.cost_missing === 1 ? "" : "s"} without cost` : undefined} />
        <Kpi label="Units" value={kindS?.units ?? 0} />
        <Kpi label="Stacks" value={kindS?.stacks ?? 0} />
      </div>}
      {cardView && f.ownership !== "own" && kindS?.cost_missing > 0 && <p className="text-xs text-muted">P/L counts only stacks with a cost.{" "}
        <button type="button" className="text-accent hover:underline" onClick={() => set({ cost_missing: "true" })}>Show the {kindS.cost_missing} without cost</button> to fix them in bulk.</p>}
      {kind === "slabs" && f.ownership !== "own" && kindS?.needs_price > 0 && <Card className="border-l-2 border-warn text-sm">
        <p>{kindS.needs_price} graded stack{kindS.needs_price === 1 ? "" : "s"} without a graded price {kindS.needs_price === 1 ? "is" : "are"} not counted in Value or P/L
          (their raw copies would add about {money(kindS.ref_raw_value)}).</p>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <Button disabled={!!running || fetchMissing.isPending} onClick={() => fetchMissing.mutate()}>Fetch missing prices</Button>
          <FetcherBadge />
          {fetchMissing.error && <span className="text-danger">{String((fetchMissing.error as Error).message)}</span>}</div>
      </Card>}
      <Card><BulkFetch /></Card>

      {cardView && <ValueChart />}

      <Filters kind={kind} f={f} set={set} facets={facets.data} dir={dir} onDir={(d) => set({ order: d })} grading={gd}
        presets={<PresetBar scope="collection" state={f} defaults={COLLECTION_DEFAULTS} keys={PRESET_KEYS} builtins={BUILTIN_PRESETS} onApply={set} />} />
      {dirty && t && <div className="flex flex-wrap items-center gap-x-5 gap-y-1 rounded-lg bg-surface-2 px-3 py-2 text-sm" role="status" aria-label="Filtered totals">
        <span className="font-medium">{t.stacks} stack{t.stacks === 1 ? "" : "s"} match</span>
        <span className="num text-muted">{t.cards} cards</span>
        <span className="num">Value <span className="font-semibold">{money(t.value)}</span></span>
        <span className="num">Cost <span className="font-semibold">{money(t.cost)}</span>{t.cost_missing > 0 && <span className="text-muted"> ({t.cost_missing} without)</span>}</span>
        {(t.listed_stacks ?? 0) > 0 && <span className="num">Listed <span className="font-semibold">{money(t.listed_value)}</span> ({t.listed_stacks})</span>}
        <span className={`num ${t.pl == null ? "text-muted" : t.pl >= 0 ? "text-ok" : "text-danger"}`}>P/L <span className="font-semibold">{t.pl == null ? "—" : money(t.pl)}</span></span>
        {showGrading && t.grading_potential != null && <span className="num" title="Sum of the positive net at grade 9 over these stacks, times copies">Grading potential <span className="font-semibold text-accent">{money(t.grading_potential)}</span>{(t.worth_stacks ?? 0) > 0 && <span className="text-muted"> ({t.worth_stacks} worth grading)</span>}</span>}
      </div>}
      {!dirty && showGrading && t?.grading_potential != null && <div className="text-sm" role="status" aria-label="Grading potential">
        <span className="num" title="Sum of the positive net at grade 9 over these stacks, times copies">Grading potential <span className="font-semibold text-accent">{money(t.grading_potential)}</span>{(t.worth_stacks ?? 0) > 0 && <span className="text-muted"> ({t.worth_stacks} worth grading)</span>}</span></div>}
      <div className="flex justify-end"><ViewToggle value={view} onChange={setView} /></div>

      <QueryError q={list} label="Collection" />
      {list.isLoading && <Skeleton className="h-64 w-full" />}
      {list.data && items.length === 0 && <EmptyState title="Nothing here">{dirty ? "No stacks match these filters." : sealedView ? "Add a sealed product with the button above." : otherView ? "Add an item with the button above." : "Add cards from the Search page."}</EmptyState>}
      {picked.size > 0 && <div className="flex flex-wrap items-center gap-3 rounded-lg bg-surface-2 px-3 py-2 text-sm" role="status">
        <span>{picked.size} stack{picked.size === 1 ? "" : "s"} selected</span>
        <Button size="sm" onClick={() => { bulk.reset(); setBulkOpen(true); }}>Edit cost &amp; type</Button>
        <Button size="sm" variant="secondary" disabled={!!running || fetchPicked.isPending} onClick={() => fetchPicked.mutate()}>Fetch prices</Button>
        {!anyOwnPicked && <Button size="sm" variant="secondary" onClick={() => { setPackIds(pickedIds); setPackOpen(true); }}>Listing pack</Button>}
        <BulkMoveOwnership kind="collection" ids={pickedIds} onDone={() => setPicked(new Set())} />
        <BulkMoveToPlace source="collection" onDone={() => setPicked(new Set())}
          rows={pickedIds.map((id) => ({ id, quantity: info.current.get(id)?.quantity ?? 1, name: info.current.get(id)?.name ?? id }))} />
        {picked.size >= 2 && !anyOwnPicked && <Button size="sm" variant="secondary" onClick={() => setBundleSaleOpen(true)}>Sell as bundle</Button>}
        {picked.size >= 2 && <Button size="sm" variant="secondary" onClick={() => setBundleBuyOpen(true)}>Bundle purchase</Button>}
        <Button size="sm" variant="secondary" onClick={() => setRemoveOpen(true)}>Remove</Button>
        <Button variant="ghost" size="sm" onClick={() => setPicked(new Set())}>Clear selection</Button>
        {fetchPicked.isSuccess && <span className="text-muted">Fetching {fetchPicked.data.cards} card{fetchPicked.data.cards === 1 ? "" : "s"}: progress shows at the top of the page.</span>}
        {fetchPicked.error && <span role="alert" className="text-danger">{fetchErrorText(fetchPicked.error)}</span>}
      </div>}
      {items.length > 0 && <>
        {view === "grid" ? <Grid items={items} picked={picked} onToggle={toggle} onOpen={setSel} /> : <Table>
          <THead>
            <Th className="w-8"><Checkbox aria-label="Select all on this page" label="" checked={allOnPage} onChange={togglePage} /></Th>
            <Th className="w-12"><span className="sr-only">Image</span></Th>
            {cols.map((c) => <Fragment key={c.key || c.label}>
              {c.key
                ? <SortTh label={c.label} num={c.num} active={f.sort === c.key} dir={dir} onSort={() => sort(c.key)} />
                : <Th>{c.label}</Th>}
              {singles && c.key === "value" && <SortTh label="Fetched" num active={f.sort === "fetched"} dir={dir} onSort={() => sort("fetched")} />}
              {showGrading && c.key === "value" && <>
                {GRADE_KEYS.map((g) => <Th key={g} num>{gradeCompany} {g}</Th>)}
                <SortTh label="Best net" num active={f.sort === "upside"} dir={dir} onSort={() => sort("upside")} /></>}
            </Fragment>)}
            <Th><span className="sr-only">Actions</span></Th>
          </THead>
          <tbody>
            {items.map((i, n) => (
              <Fragment key={i.id}>
              {f.group === "place" && (n === 0 || groupOf(items[n - 1]) !== groupOf(i)) &&
                <Tr className="bg-surface-2"><Td colSpan={cols.length + 3 + extraCols} className="text-xs font-semibold">{groupOf(i)}</Td></Tr>}
              <Tr className="cursor-pointer hover:bg-surface-2" onClick={() => setSel(i)}>
                <Td><span onClick={(e) => e.stopPropagation()}><Checkbox aria-label={`Select ${i.card?.name} ${detail(i)}`} label="" checked={picked.has(i.id)} onChange={() => toggle(i.id)} /></span></Td>
                <Td>{i.card?.images?.small && <img src={i.card.images.small} alt="" loading="lazy" className="h-12 rounded-sm" />}</Td>
                <Td><Link className="font-medium hover:underline" to={`/cards/${encodeURIComponent(i.card_id)}`} onClick={(e) => e.stopPropagation()}>{i.card?.name}</Link>
                  {singles && i.ownership === "own" && <> <Badge tone="accent">Own</Badge></>}</Td>
                <Td className="text-muted">{i.card?.set?.name}{i.card?.kind === "sealed" ? "" : ` #${i.card?.number}`}</Td>
                {!singles && <Td className="text-muted">{detail(i)} {i.ownership === "own" && <Badge tone="accent">Own</Badge>} {i.sale?.status === "listed" && <SaleBadge sale={i.sale} quantity={i.quantity} />}</Td>}
                <Td num>{i.quantity}</Td>
                <Td><PlaceChips i={i} /><div><OwnedBadge i={i} /></div></Td>
                {singles && <Td>{i.ownership === "own" ? <span className="text-muted">Not for sale</span> : <SaleBadge sale={i.sale} quantity={i.quantity} />}</Td>}
                <Td num><Value i={i} plain={singles} /></Td>
                {singles && <Td num><FetchedCell i={i} /></Td>}
                {showGrading && GRADE_KEYS.map((g) => <Td key={g} num><GradeCellView cell={i.grade_upside?.grades?.[g]} pop={i.grade_upside?.pop} grade={g} company={i.grade_upside?.company} /></Td>)}
                {showGrading && <Td num><BestNet u={i.grade_upside} />{i.grade_upside?.worth && <div><Badge tone="ok">Worth grading</Badge></div>}</Td>}
                <Td num><div>{money(i.cost)}</div><AcqBadge type={i.acquired?.type} /></Td>
                <Td num className={i.pl == null ? "text-muted" : i.pl >= 0 ? "text-ok" : "text-danger"}>{i.pl == null ? "—" : money(i.pl)}</Td>
                <Td className="w-16">
                  <span className="flex justify-end gap-1" onClick={(e) => e.stopPropagation()}>
                    <Link to={`/alerts?stack=${i.id}`} aria-label={`Create alert for ${i.card?.name}`} title="Create alert" className="rounded p-1 text-muted hover:bg-surface hover:text-fg"><Bell size={14} /></Link>
                    <button type="button" aria-label={`Details for ${i.card?.name}`} title="Details" onClick={() => setSel(i)} className="rounded p-1 text-muted hover:bg-surface hover:text-fg"><ChevronRight size={14} /></button>
                  </span></Td>
              </Tr>
              </Fragment>))}
          </tbody>
        </Table>}
        <Pagination page={Number(f.page)} pageSize={Number(f.size)} total={list.data?.total ?? 0}
          onPage={(p) => set({ page: String(p) }, true)} onPageSize={(n) => set({ size: String(n) })} />
      </>}
      <Drawer open={!!sel} onClose={() => setSel(null)} title={cur?.card?.name ?? "Details"}>{cur && <Details i={cur} onGone={() => setSel(null)} onPublish={(id) => { setSel(null); setPackIds([id]); setPackOpen(true); }} />}</Drawer>
      <BulkRemoveDrawer kind="stacks" ids={pickedIds} copies={pickedCopies} open={removeOpen} onClose={() => setRemoveOpen(false)}
        onDone={() => setPicked(new Set())}
        onChanged={() => { qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["dashboard"] }); qc.invalidateQueries({ queryKey: ["exits"] }); }} />
      {bundleSaleOpen && <BundleSale open rows={pickedIds.map((id) => ({ id, quantity: info.current.get(id)?.quantity ?? 1, name: info.current.get(id)?.name ?? id }))}
        onClose={() => setBundleSaleOpen(false)} onDone={() => setPicked(new Set())} />}
      {bundleBuyOpen && <BundlePurchase open rows={pickedIds.map((id) => ({ id, quantity: info.current.get(id)?.quantity ?? 1, name: info.current.get(id)?.name ?? id,
        card_id: info.current.get(id)?.card_id, manual: info.current.get(id)?.manual }))}
        onClose={() => setBundleBuyOpen(false)} onDone={() => setPicked(new Set())} />}
      <ListingPackDrawer ids={packIds} open={packOpen} onClose={() => setPackOpen(false)} />
      <Drawer open={bulkOpen} onClose={() => { setBulkOpen(false); if (bulk.isSuccess) setPicked(new Set()); }} title={`Edit cost & type · ${picked.size} stack${picked.size === 1 ? "" : "s"}`}>
        <AcquiredForm bulk busy={bulk.isPending} submitLabel={`Apply to ${picked.size}`} onSubmit={(p) => bulk.mutate(p)} />
        {bulk.error && <p role="alert" className="mt-2 text-sm text-danger">{String((bulk.error as Error).message)}</p>}
        {bulk.isSuccess && <p className="mt-2 text-sm text-ok" role="status">Updated {bulk.data.updated}, unchanged {bulk.data.unchanged}{bulk.data.missing.length ? `, ${bulk.data.missing.length} not found` : ""}. Each change is in the stack's edit history.</p>}
      </Drawer>
    </div>
  );
}
