import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, money, type BundleNewItemIn, type BundlePurchaseBody } from "../../lib/api";
import { usePriceFetchJob } from "../../lib/fetchJob";
import { useBundleDialog } from "../../hooks/useBundlePreview";
import { centsToInput, parseEuros } from "../../lib/money";
import { COPY_CONDITIONS } from "../../lib/conditions";
import { variantLabel } from "../../lib/variants";
import { Badge, Button, Combobox, Field, Input, Modal, MoneyInput, SegmentedControl, Select, Stepper, Td, Tr } from "../ui";
import { Adjustment, BundleFooter, BundleTable, PreviewError, WeightInput } from "./BundleTable";
import { BundleResult } from "./BundleResult";

const today = () => new Date().toISOString().slice(0, 10);
const LANGS = [["en", "English"], ["ja", "Japanese"], ["de", "German"], ["fr", "French"], ["it", "Italian"], ["es", "Spanish"], ["pt", "Portuguese"], ["ko", "Korean"], ["zh", "Chinese"]]
  .map(([value, label]) => ({ value, label }));

type Row = { key: string; card_id: string; label: string; image?: string | null; variants: string[]; variant: string | null; language: string; condition: string; quantity: number };
type Side = "own" | "selling";

/** Buy a bundle: cards that are not in the collection yet, bought together for one price. The server splits the price by the
 *  reference (market) price and creates the stacks with their cost; the preview shows every cost and the % of market live.
 *  Paid and % of market fill each other: the one typed last is sent, the other shows the server's figure. */
export default function BundleBuy({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone?: () => void }) {
  const qc = useQueryClient();
  const [rows, setRows] = useState<Row[]>([]);
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [driver, setDriver] = useState<"paid" | "percent">("paid");
  const [paid, setPaid] = useState("");
  const [pct, setPct] = useState("");
  const [side, setSide] = useState<Side>("own");
  const [date, setDate] = useState(today());
  const [source, setSource] = useState("");
  const [note, setNote] = useState("");
  const seq = useRef(0);
  const found = useRef(new Map<string, any>());

  const search = async (q: string, page: number) => {
    const r = await api.cards({ q, page, page_size: 20 });
    for (const c of r.items) found.current.set(c.id, c);
    return { options: r.items.map((c: any) => ({ value: c.id, label: `${c.name} · ${c.set?.name ?? ""} #${c.number}`, image: c.images?.small })), more: r.page * r.page_size < r.total };
  };
  const addCard = (id: string, label: string) => {
    if (!id) return;
    const c = found.current.get(id);
    const variants: string[] = c?.variants ?? [];
    setRows((rs) => [...rs, { key: `r${++seq.current}`, card_id: id, label, image: c?.images?.small, variants, variant: variants[0] ?? null, language: "en", condition: "NM", quantity: 1 }]);
  };
  const upd = (key: string, p: Partial<Row>) => setRows((rs) => rs.map((r) => r.key === key ? { ...r, ...p } : r));
  const drop = (key: string) => setRows((rs) => rs.filter((r) => r.key !== key));

  const new_items: BundleNewItemIn[] = rows.map((r) => {
    const w = parseEuros(weights[r.key] ?? "");
    return { key: r.key, card_id: r.card_id, variant: r.variant, language: r.language, condition: r.condition, quantity: r.quantity,
      ...(weights[r.key] !== undefined && w !== null ? { weight: w } : {}) };
  });
  const paidCents = parseEuros(paid);
  const pctNum = pct.trim() === "" ? null : Number(pct.trim().replace(",", "."));
  const money_ = driver === "paid" ? (paidCents === null ? null : { total: paidCents }) : (pctNum === null || !Number.isFinite(pctNum) || pctNum < 0 || pctNum > 1000 ? null : { percent: pctNum });
  const body: BundlePurchaseBody | null = rows.length === 0 || money_ === null ? null
    : { new_items, ...money_, ownership: side, date: date || null, source: source.trim() || null, note: note.trim() || null };
  const { p, pv, byId, confirm, result, close, can } = useBundleDialog<BundlePurchaseBody>({
    name: "bundle-buy-preview", open, rowCount: rows.length, body, preview: api.bundlePurchasePreview, submit: api.bundlePurchase, onClose, onDone: onDone ?? (() => {}),
    onSaved: () => { qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["trade"] }); } });
  const refresh = () => qc.invalidateQueries({ queryKey: ["bundle-buy-preview"] });
  const { running } = usePriceFetchJob(refresh);
  const missing = rows.filter((r) => byId.get(r.key)?.weight_source === "missing");
  const fetchable = [...new Set(missing.map((r) => r.card_id))];
  const fetchMissing = useMutation({ mutationFn: () => api.fetchPrices({ cards: fetchable }), onSettled: () => qc.invalidateQueries({ queryKey: ["jobs"] }) });

  const paidShown = driver === "paid" ? paid : (p?.total != null ? centsToInput(p.total) : "");
  const pctShown = driver === "percent" ? pct : (p?.percent != null ? String(p.percent) : "");
  const sideLabel = (s?: Side) => s === "selling" ? "Selling" : "Own";

  return (
    <Modal wide open={open} onClose={close} title="Buy a bundle"
      footer={<BundleFooter done={!!result} can={can} pending={confirm.isPending} error={confirm.error} onConfirm={() => confirm.mutate()} onClose={close}
        label={`Add ${rows.length} card${rows.length === 1 ? "" : "s"} for ${p?.total != null ? money(p.total) : "…"}`} pendingLabel="Adding…" />}>
      {result ? <BundleResult
        message={<>Bought {result.members.length} card{result.members.length === 1 ? "" : "s"} for {money(result.total)}: {result.members.filter((m) => m.created).length} new stack{result.members.filter((m) => m.created).length === 1 ? "" : "s"} in {sideLabel(result.ownership)}
          {result.members.some((m) => m.merged) && <>, {result.members.filter((m) => m.merged).length} joined an existing stack</>}.</>}
        extra={<p className="text-muted"><Link className="text-accent hover:underline" to={`/collection/singles?ownership=${result.ownership ?? "own"}`}>See them in Singles ({sideLabel(result.ownership)})</Link>
          {" · "}<Link className="text-accent hover:underline" to="/trade/bought">Trade &gt; Bought</Link></p>}
        members={result.members.map((m) => <li key={m.stack_id}>{m.name}{m.quantity > 1 ? ` ×${m.quantity}` : ""}: {money(m.per_copy)} per copy{m.merged ? " (joined your stack, cost averaged)" : ""}
          {m.conflict && <span className="text-warn"> · the stack had another cost type: check it</span>}</li>)} />
      : <div className="space-y-4 text-sm">
        <Field label="Add a card">
          <Combobox aria-label="Add a card" cacheKey="bundle-buy-cards" value="" placeholder="Search the catalog…" onChange={addCard} fetchPage={search} />
        </Field>
        {rows.length === 0 && <p className="text-xs text-muted">Search and pick each card you bought. Different conditions of one card are separate rows.</p>}
        {rows.length > 0 && <>
          <div className="grid gap-3 sm:grid-cols-5">
            <MoneyInput label="Paid (EUR)" aria-label="Paid" value={paidShown} onChange={(v) => { setDriver("paid"); setPaid(v); }} placeholder="14.00" />
            <Field label="% of market"><Input aria-label="% of market" inputMode="decimal" value={pctShown} placeholder="70"
              onChange={(e) => { setDriver("percent"); setPct(e.target.value); }} /></Field>
            <Field label="Date"><Input aria-label="Date" type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
            <Field label="Bought from"><Input aria-label="Source" maxLength={100} value={source} onChange={(e) => setSource(e.target.value)} placeholder="Vinted, shop, friend" /></Field>
            <Field label="Note"><Input aria-label="Note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <SegmentedControl label="Add to" value={side} onChange={setSide} options={[{ value: "own", label: "Own" }, { value: "selling", label: "Selling" }]} />
            <span className="text-xs text-muted">{side === "own" ? "Your own collection: not listed or sold until you move it to Selling." : "For sale: counts in the selling stock."}</span>
          </div>
          {missing.length > 0 && <div className="flex flex-wrap items-center gap-2 rounded border border-warn/40 p-2 text-warn" role="status">
            <span>{missing.length} card{missing.length === 1 ? "" : "s"} without a market price: fetch it or type one.</span>
            <Button size="sm" variant="secondary" disabled={!!running || fetchMissing.isPending} onClick={() => fetchMissing.mutate()}>Fetch missing prices</Button>
            {running && <span className="text-muted">Fetching… the table updates when it ends.</span>}
            {fetchMissing.error && <span role="alert" className="text-danger">{(fetchMissing.error as Error).message}</span>}
          </div>}
          <BundleTable heads={[{ label: "Card", className: "min-w-[16rem]" }, { label: "Variant", className: "min-w-[8rem]" }, { label: "Language" }, { label: "Condition" }, { label: "Copies", num: true }, { label: "Market / copy (EUR)", num: true, className: "min-w-[14rem]" },
            { label: "Cost per copy", num: true }, { label: "Row cost", num: true }, { label: "% of market", num: true }, { label: "" }]}>
            {rows.map((r) => {
              const x = byId.get(r.key);
              const w = weights[r.key] ?? centsToInput(x?.weight);
              return <Tr key={r.key}>
                <Td className="min-w-[16rem]"><div className="flex items-center gap-2">{r.image && <img src={r.image} alt="" className="h-10 shrink-0 rounded" />}
                  <div>{r.label}
                    {x?.joins && <div><Badge tone="accent">joins your stack of {x.joins.quantity}</Badge></div>}
                    {x?.errors.map((e, i) => x.weight_source !== "missing" && <div key={i} className="text-xs text-danger">{e.msg}</div>)}</div></div></Td>
                <Td className="min-w-[8rem] whitespace-nowrap">{r.variants.length > 1
                  ? <div className="w-32"><Select aria-label={`Variant of ${r.label}`} value={r.variant ?? r.variants[0]} onChange={(v) => upd(r.key, { variant: v })} options={r.variants.map((v) => ({ value: v, label: variantLabel(v) }))} /></div>
                  : <span className="text-muted">{variantLabel(r.variant)}</span>}</Td>
                <Td><div className="w-28"><Select aria-label={`Language of ${r.label}`} value={r.language} onChange={(v) => upd(r.key, { language: v })} options={LANGS} /></div></Td>
                <Td><div className="w-20"><Select aria-label={`Condition of ${r.label}`} value={r.condition} onChange={(v) => upd(r.key, { condition: v })} options={COPY_CONDITIONS.map((c) => ({ value: c, label: c }))} /></div></Td>
                <Td num className="whitespace-nowrap"><Stepper label={`Copies of ${r.label}`} value={r.quantity} min={1} max={99} onChange={(v) => upd(r.key, { quantity: v })} /></Td>
                <Td num><WeightInput label={`Market price of ${r.label}`} width="w-24" value={w} placeholder="no price" source={x?.weight_source}
                  onChange={(v) => setWeights({ ...weights, [r.key]: v })} /></Td>
                <Td num className="whitespace-nowrap font-medium">{x?.per_copy == null ? "—" : money(x.per_copy)}
                  {!!x?.rounding && <div className="text-xs font-normal text-muted" title="Cost is stored per copy in whole cents">{x.rounding > 0 ? "+" : ""}{money(x.rounding)} rounding</div>}</Td>
                <Td num className="whitespace-nowrap">{x?.share == null ? "—" : money(x.share)}</Td>
                <Td num className="whitespace-nowrap" aria-label={`% of market of ${r.label}`}>{x?.market_pct == null ? "—" : `${x.market_pct} %`}</Td>
                <Td className="whitespace-nowrap"><Button size="sm" variant="secondary" aria-label={`Remove ${r.label}`} onClick={() => drop(r.key)}>Remove</Button></Td>
              </Tr>; })}
          </BundleTable>
          <PreviewError error={pv.error} />
          {p && p.reference_total != null && <div className="space-y-1" aria-label="Bundle summary">
            <p className="num">Market value {money(p.reference_total)} · paid {money(p.total)}{p.percent != null && <> · <span className="font-semibold">{p.percent} % of market</span></>}
              <Adjustment p={p} plus="saving" minus="premium" />
              {!!p.rounding && <span className="text-muted"> · {p.rounding > 0 ? "+" : ""}{money(p.rounding)} rounding</span>}</p>
          </div>}
          {body === null && <p className="text-xs text-muted">Type what you paid, or the % of market, to see each card's cost.</p>}
        </>}
      </div>}
    </Modal>);
}
