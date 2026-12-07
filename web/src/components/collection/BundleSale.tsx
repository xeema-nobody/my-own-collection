import { useMemo, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, type BundleItemIn, type BundleRecord, type BundleSaleBody, type Platform } from "../../lib/api";
import { PLATFORMS } from "./platforms";
import { SOURCE_LABEL, centsToEuros, eurosToCents, useDebounced } from "./bundleUtil";
import { Badge, Button, Field, Input, Modal, Select, Table, Td, Th, THead, Tr } from "../ui";

export type BundleRow = { id: string; name: string; quantity: number };

const today = () => new Date().toISOString().slice(0, 10);

/** Sell several stacks as one bundle (Vinted: one offer for several listings). The server splits the price in
 *  proportion to each item's weight and rounds in cents; this dialog only shows what the preview endpoint returns. */
export default function BundleSale({ open, rows, onClose, onDone }: { open: boolean; rows: BundleRow[]; onClose: () => void; onDone: () => void }) {
  const qc = useQueryClient();
  const [total, setTotal] = useState("");
  const [platform, setPlatform] = useState<Platform>("vinted");
  const [fees, setFees] = useState("");
  const [ship, setShip] = useState("");
  const [date, setDate] = useState(today());
  const [note, setNote] = useState("");
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [qtys, setQtys] = useState<Record<string, string>>({});
  const [result, setResult] = useState<BundleRecord | null>(null);

  const items: BundleItemIn[] = rows.map((r) => {
    const w = eurosToCents(weights[r.id] ?? "");
    const q = Math.min(Math.max(parseInt(qtys[r.id] ?? "", 10) || r.quantity, 1), r.quantity);
    return { id: r.id, ...(q !== r.quantity ? { quantity: q } : {}), ...(weights[r.id] !== undefined && w !== null ? { weight: w } : {}) };
  });
  const totalCents = eurosToCents(total);
  const body: BundleSaleBody | null = totalCents === null ? null : {
    items, total: totalCents, fees: eurosToCents(fees), shipping_paid: eurosToCents(ship), platform, date: date || null, note: note.trim() || null };
  const key = useDebounced(JSON.stringify(body));
  const pv = useQuery({ queryKey: ["bundle-sale-preview", key], enabled: open && body !== null && rows.length > 0,
    queryFn: () => api.bundleSalePreview(JSON.parse(key) as BundleSaleBody), placeholderData: keepPreviousData, retry: false });
  const p = body ? pv.data : undefined;
  const byId = useMemo(() => new Map((p?.items ?? []).map((x) => [x.id, x])), [p]);
  const confirm = useMutation({
    mutationFn: () => api.bundleSale(body!),
    onSuccess: (r) => { setResult(r); for (const k of ["collection", "dashboard", "exits", "bundles"]) qc.invalidateQueries({ queryKey: [k] }); },
  });
  const close = () => { const done = !!result; confirm.reset(); setResult(null); onClose(); if (done) onDone(); };
  const stale = key !== JSON.stringify(body) || pv.isFetching;
  const can = !!p && p.ok && !stale && !confirm.isPending && body !== null;

  return (
    <Modal open={open} onClose={close} title={`Sell as bundle · ${rows.length} stacks`}
      footer={result ? <Button onClick={close}>Close</Button> : <div className="flex flex-wrap items-center gap-2">
        <Button disabled={!can} onClick={() => confirm.mutate()}>{confirm.isPending ? "Selling…" : `Sell bundle for ${totalCents === null ? "…" : money(totalCents)}`}</Button>
        <Button variant="secondary" onClick={close}>Cancel</Button>
        {confirm.error && <span role="alert" className="text-sm text-danger">{(confirm.error as Error).message}</span>}
      </div>}>
      {result ? <div className="space-y-2 text-sm" role="status">
        <p className="text-ok">Sold {result.members.length} stacks together for {money(result.total)}.{result.realised != null && <> Realised <span className={result.realised >= 0 ? "text-ok" : "text-danger"}>{money(result.realised)}</span>.</>}</p>
        {(result.delist?.length ?? 0) > 0 && <p className="text-warn">Delist from: {result.delist!.join(", ")}.</p>}
        <ul className="list-disc pl-5 text-muted">{result.members.map((m) => <li key={m.stack_id}>{m.name}: {money(m.share)}</li>)}</ul>
      </div> : <div className="space-y-4 text-sm">
        <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <Field label="Sold for, whole bundle (EUR)"><Input aria-label="Bundle total" inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} placeholder="12.00" /></Field>
          <Field label="Platform"><Select aria-label="Platform" value={platform} onChange={(v) => setPlatform((v || "vinted") as Platform)} options={PLATFORMS} /></Field>
          <Field label="Fees (EUR)"><Input aria-label="Fees" inputMode="decimal" value={fees} onChange={(e) => setFees(e.target.value)} /></Field>
          <Field label="Shipping paid (EUR)"><Input aria-label="Shipping paid" inputMode="decimal" value={ship} onChange={(e) => setShip(e.target.value)} /></Field>
          <Field label="Date"><Input aria-label="Date" type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
          <Field label="Note"><Input aria-label="Note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} placeholder="offer 10, counter 12" /></Field>
        </div>
        <Table>
          <THead><Th>Item</Th><Th num>Copies</Th><Th num>Weight / copy (EUR)</Th><Th num>Final price</Th><Th num>Per copy</Th><Th num>Realised</Th></THead>
          <tbody>{rows.map((r) => {
            const x = byId.get(r.id);
            const w = weights[r.id] ?? centsToEuros(x?.weight);
            return <Tr key={r.id}>
              <Td>{r.name}{x?.errors.map((e, i) => <div key={i} className="text-xs text-danger">{e.msg}</div>)}</Td>
              <Td num>{r.quantity > 1 ? <Input aria-label={`Copies of ${r.name}`} className="w-16 text-right" type="number" min={1} max={r.quantity}
                value={qtys[r.id] ?? String(r.quantity)} onChange={(e) => setQtys({ ...qtys, [r.id]: e.target.value })} /> : 1}</Td>
              <Td num><div className="flex items-center justify-end gap-2">
                <Input aria-label={`Weight of ${r.name}`} className="w-24 text-right" inputMode="decimal" value={w} placeholder={x?.weight_source === "missing" ? "type a price" : ""}
                  onChange={(e) => setWeights({ ...weights, [r.id]: e.target.value })} />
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
          {p.realised != null && <p className="num">Realised on the items with a known cost: <span className={p.realised >= 0 ? "text-ok" : "text-danger"}>{money(p.realised)}</span></p>}
          {(p.delist?.length ?? 0) > 0 && <p className="text-warn">Other platforms still list some of these: {p.delist!.join(", ")}.</p>}
        </div>}
        {body === null && <p className="text-xs text-muted">Type the price the bundle sold for to see each item's share.</p>}
      </div>}
    </Modal>);
}
