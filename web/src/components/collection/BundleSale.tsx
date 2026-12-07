import { useEffect, useMemo, useRef, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, type AvailableCopy, type BundleItemIn, type BundleRecord, type BundleSaleBody, type Platform } from "../../lib/api";
import { PLATFORMS } from "./platforms";
import { SOURCE_LABEL, useDebounced } from "./bundleUtil";
import { centsToInput, parseEuros } from "../../lib/money";
import { Badge, Button, Field, Input, Modal, Select, Table, Td, Th, THead, Tr } from "../ui";

export type BundleRow = { id: string; name: string; quantity: number };

const today = () => new Date().toISOString().slice(0, 10);
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** One toggle per copy of a stack: which copies are published (and where, at what price, with how many photos) is the
 *  server's answer; the choice is sent back as `copies`. */
function CopyChips({ name, copies, chosen, onToggle }: { name: string; copies: AvailableCopy[]; chosen: number[]; onToggle: (c: number) => void }) {
  return <div className="my-1 flex flex-col items-start gap-1" role="group" aria-label={`Copies of ${name}`}>
    {copies.map((c) => {
      const on = chosen.includes(c.copy);
      const label = c.published
        ? `#${c.copy} ${c.platforms.map(cap).join(" + ")}${c.ask != null ? ` ${money(c.ask)}` : ""}${c.photos ? ` · ${c.photos} photo${c.photos === 1 ? "" : "s"}` : ""}`
        : `#${c.copy} not published${c.photos ? ` · ${c.photos} photo${c.photos === 1 ? "" : "s"}` : ""}`;
      return <button key={c.copy} type="button" aria-pressed={on} onClick={() => onToggle(c.copy)}
        className={`rounded-full border px-2 py-0.5 text-xs transition ${on ? "border-accent bg-accent/15 text-accent" : "border-border text-muted hover:text-text"} ${c.published ? "" : "italic"}`}>{label}</button>;
    })}
  </div>;
}

/** Sell several stacks as one bundle (Vinted: one offer for several listings). The server splits the price in
 *  proportion to each item's weight and rounds in cents; this dialog only shows what the preview endpoint returns. */
export default function BundleSale({ open, rows, onClose, onDone }: { open: boolean; rows: BundleRow[]; onClose: () => void; onDone: () => void }) {
  const qc = useQueryClient();
  const [total, setTotal] = useState("");
  const [totalTyped, setTotalTyped] = useState(false);   // false = the field still holds the default (the listed / reference total)
  const [platform, setPlatform] = useState<Platform>("vinted");
  const [fees, setFees] = useState("");
  const [ship, setShip] = useState("");
  const [date, setDate] = useState(today());
  const [note, setNote] = useState("");
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [chosen, setChosen] = useState<Record<string, number[]>>({});   // copies picked by the user (or defaulted to the published ones)
  const defaulted = useRef<Set<string>>(new Set());
  const [result, setResult] = useState<BundleRecord | null>(null);

  const items: BundleItemIn[] = rows.map((r) => {
    const w = parseEuros(weights[r.id] ?? "");
    return { id: r.id, ...(chosen[r.id] ? { copies: chosen[r.id] } : {}), ...(weights[r.id] !== undefined && w !== null ? { weight: w } : {}) };
  });
  const totalCents = parseEuros(total);
  // until a price is typed the preview runs with 0 only to learn the items, copies and the reference total
  const probe = totalCents === null && !totalTyped;
  const body: BundleSaleBody | null = totalCents === null && !probe ? null : {
    items, total: totalCents ?? 0, fees: parseEuros(fees), shipping_paid: parseEuros(ship), platform, date: date || null, note: note.trim() || null };
  const key = useDebounced(JSON.stringify(body));
  const pv = useQuery({ queryKey: ["bundle-sale-preview", key], enabled: open && body !== null && key !== "null" && rows.length > 0,
    queryFn: () => api.bundleSalePreview(JSON.parse(key) as BundleSaleBody), placeholderData: keepPreviousData, retry: false });
  const p = body ? pv.data : undefined;
  // default "Buyer pays" = the server's reference total (sum of the listed / reference prices of the chosen copies)
  useEffect(() => {
    if (!totalTyped && p?.reference_total != null) setTotal(centsToInput(p.reference_total));
  }, [p, totalTyped]);
  const byId = useMemo(() => new Map((p?.items ?? []).map((x) => [x.id, x])), [p]);
  // default selection = the published copies (docs/bundles.md E1) when only some of the copies are published
  useEffect(() => {
    const add: Record<string, number[]> = {};
    for (const x of p?.items ?? []) {
      const ac = x.available_copies;
      if (!ac || ac.length < 2 || defaulted.current.has(x.id)) continue;
      defaulted.current.add(x.id);
      const pub = ac.filter((c) => c.published).map((c) => c.copy);
      if (pub.length > 0 && pub.length < ac.length) add[x.id] = pub;
    }
    if (Object.keys(add).length) setChosen((c) => ({ ...add, ...c }));
  }, [p]);
  const toggle = (id: string, current: number[], copy: number) => {
    const next = current.includes(copy) ? current.filter((c) => c !== copy) : [...current, copy].sort((a, b) => a - b);
    if (next.length === 0) return;                         // at least one copy stays selected
    setChosen((c) => ({ ...c, [id]: next }));
  };
  const confirm = useMutation({
    mutationFn: () => api.bundleSale(body!),
    onSuccess: (r) => { setResult(r); for (const k of ["collection", "dashboard", "exits", "bundles"]) qc.invalidateQueries({ queryKey: [k] }); },
  });
  const close = () => { const done = !!result; confirm.reset(); setResult(null); onClose(); if (done) onDone(); };
  const stale = key !== JSON.stringify(body) || pv.isFetching;
  const can = !!p && p.ok && !stale && !confirm.isPending && body !== null && totalCents !== null;

  return (
    <Modal open={open} onClose={close} title={`Sell as bundle · ${rows.length} stacks`}
      footer={result ? <Button onClick={close}>Close</Button> : <div className="flex flex-wrap items-center gap-2">
        <Button disabled={!can} onClick={() => confirm.mutate()}>{confirm.isPending ? "Selling…" : `Sell bundle for ${totalCents === null ? "…" : money(totalCents)}`}</Button>
        <Button variant="secondary" onClick={close}>Cancel</Button>
        {confirm.error && <span role="alert" className="text-sm text-danger">{(confirm.error as Error).message}</span>}
      </div>}>
      {result ? <div className="space-y-2 text-sm" role="status">
        <p className="text-ok">Sold {result.members.length} stacks together for {money(result.total)}.{result.net != null && <> You receive {money(result.net)}.</>}{result.realised != null && <> Realised <span className={result.realised >= 0 ? "text-ok" : "text-danger"}>{money(result.realised)}</span>.</>}</p>
        {(result.delist?.length ?? 0) > 0 && <p className="text-warn">Delist from: {result.delist!.join(", ")}.</p>}
        <ul className="list-disc pl-5 text-muted">{result.members.map((m) => {
          const multi = (rows.find((r) => r.id === m.stack_id)?.quantity ?? 1) > 1 && (m.copies?.length ?? 0) > 0;
          const closed = result.closed?.find((c) => c.name === m.name && JSON.stringify(c.copies) === JSON.stringify(m.copies));
          return <li key={m.stack_id}>{m.name}{multi && ` ${m.copies!.length === 1 ? "copy" : "copies"} ${m.copies!.join(", ")}`}
            {closed ? `: ${closed.platforms.map(cap).join(" + ")} listing closed here, ${multi ? "copy leaves" : "card leaves"} the collection` : multi ? ": copy leaves the collection" : ""} ({money(m.share)})</li>; })}</ul>
      </div> : <div className="space-y-4 text-sm">
        <div className="grid items-end gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <Field label="Buyer pays, whole bundle (EUR)"><Input aria-label="Bundle total" inputMode="decimal" value={total} onChange={(e) => { setTotalTyped(true); setTotal(e.target.value); }} placeholder="12.00" /></Field>
          <Field label="Platform"><Select aria-label="Platform" value={platform} onChange={(v) => setPlatform((v || "vinted") as Platform)} options={PLATFORMS} /></Field>
          <Field label="Fees (EUR)"><Input aria-label="Fees" inputMode="decimal" value={fees} onChange={(e) => setFees(e.target.value)} /></Field>
          <Field label="Shipping paid (EUR)"><Input aria-label="Shipping paid" inputMode="decimal" value={ship} onChange={(e) => setShip(e.target.value)} /></Field>
          <Field label="Date"><Input aria-label="Date" type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
          <Field label="Note"><Input aria-label="Note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} placeholder="offer 10, counter 12" /></Field>
        </div>
        <p className="-mt-2 text-xs text-muted">Leave fees and shipping empty when the buyer pays them (Vinted).</p>
        <Table>
          <THead><Th>Item</Th><Th>Copies sold</Th><Th num>Weight / copy (EUR)</Th><Th num>Final price</Th><Th num>Per copy</Th><Th num>Realised</Th></THead>
          <tbody>{rows.map((r) => {
            const x = byId.get(r.id);
            const w = weights[r.id] ?? centsToInput(x?.weight);
            const sel = chosen[r.id] ?? x?.copies ?? [];
            return <Tr key={r.id}>
              <Td>{r.name.split(" · ")[0]}{r.name.includes(" · ") && <div className="text-xs text-muted">{r.name.split(" · ").slice(1).join(" · ")}</div>}{x?.errors.map((e, i) => <div key={i} className="text-xs text-danger">{e.msg}</div>)}
                {x?.ambiguous && <div className="text-xs text-warn">{(x.available_copies ?? []).filter((c) => c.published).length} copies are published: choose the one that is sold.</div>}</Td>
              <Td>{r.quantity > 1 ? (x?.available_copies ? <CopyChips name={r.name} copies={x.available_copies} chosen={sel} onToggle={(c) => toggle(r.id, sel, c)} /> : <span className="text-muted">…</span>) : 1}</Td>
              <Td num><div className="flex items-center justify-end gap-2">
                <div className="w-20"><Input aria-label={`Weight of ${r.name}`} className="text-right" inputMode="decimal" value={w} placeholder={x?.weight_source === "missing" ? "type a price" : ""}
                  onChange={(e) => setWeights({ ...weights, [r.id]: e.target.value })} /></div>
                {x && <Badge tone={x.weight_source === "missing" ? "warn" : x.weight_source === "manual" ? "accent" : "neutral"}>{SOURCE_LABEL[x.weight_source]}</Badge>}</div></Td>
              <Td num className="font-medium">{x?.share == null ? "—" : money(x.share)}</Td>
              <Td num className="text-muted">{x?.per_copy == null ? "—" : money(x.per_copy)}</Td>
              <Td num className={x?.realised == null ? "text-muted" : x.realised >= 0 ? "text-ok" : "text-danger"}>{x?.realised == null ? "—" : money(x.realised)}</Td>
            </Tr>; })}</tbody>
        </Table>
        {pv.error && <p role="alert" className="text-danger">{(pv.error as Error).message}</p>}
        {p && <div className="space-y-1" aria-label="Bundle summary">
          {p.reference_total != null && <p className="num">Listed / reference total {money(p.reference_total)} → sold for {money(p.total)}
            {p.adjustment != null && <> · {p.adjustment >= 0 ? "discount" : "premium"} <span className="font-semibold">{money(Math.abs(p.adjustment))}</span>{p.adjustment_pct != null && ` (${Math.abs(p.adjustment_pct)} %)`}</>}</p>}
          {p.equal_split && <p className="text-xs text-muted">All weights are 0, so the price is split equally.</p>}
          <p className="num" aria-label="You receive">You receive: <span className="font-semibold">{money(p.net ?? p.total)}</span>
            {((p.fees_total ?? 0) > 0 || (p.shipping_total ?? 0) > 0) && <span className="text-muted"> ({money(p.total)} − fees {money(p.fees_total ?? 0)} − shipping {money(p.shipping_total ?? 0)})</span>}</p>
          {p.realised != null && <p className="num">Realised on the items with a known cost: <span className={p.realised >= 0 ? "text-ok" : "text-danger"}>{money(p.realised)}</span></p>}
          {(p.delist?.length ?? 0) > 0 && <p className="text-warn">Other platforms still list some of these: {p.delist!.join(", ")}.</p>}
        </div>}
        {body === null && <p className="text-xs text-muted">Type the price the bundle sold for to see each item's share.</p>}
      </div>}
    </Modal>);
}
