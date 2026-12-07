import { useMemo, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, type BundleItemIn, type BundlePurchaseBody, type BundleRecord } from "../../lib/api";
import { usePriceFetchJob } from "../../lib/fetchJob";
import { SOURCE_LABEL, useDebounced } from "./bundleUtil";
import { centsToInput, parseEuros } from "../../lib/money";
import { Badge, Button, Field, Input, Modal, Table, Td, Th, THead, Tr } from "../ui";
import { afterStackChange } from "../../lib/invalidate";

/** `manual`: the price is typed by the user (Others, sealed of a game without a scraped source); otherwise it is fetched. */
export type PurchaseRow = { id: string; name: string; quantity: number; card_id?: string; manual?: boolean };

const today = () => new Date().toISOString().slice(0, 10);

/** One price paid for several stacks: each item's reference price (ours, fetched, or typed) decides its share of what
 *  was really paid; the server writes that as the cost of every stack, so P/L is right when it is sold. */
export default function BundlePurchase({ open, rows, onClose, onDone }: { open: boolean; rows: PurchaseRow[]; onClose: () => void; onDone: () => void }) {
  const qc = useQueryClient();
  const [total, setTotal] = useState("");
  const [date, setDate] = useState(today());
  const [source, setSource] = useState("");
  const [note, setNote] = useState("");
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [unit, setUnit] = useState<Record<string, string>>({});
  const [result, setResult] = useState<BundleRecord | null>(null);

  const items: BundleItemIn[] = rows.map((r) => {
    const w = parseEuros(weights[r.id] ?? "");
    return { id: r.id, ...(weights[r.id] !== undefined && w !== null ? { weight: w } : {}) };
  });
  const totalCents = parseEuros(total);
  const body: BundlePurchaseBody | null = totalCents === null ? null : { items, total: totalCents, date: date || null, source: source.trim() || null, note: note.trim() || null };
  const key = useDebounced(JSON.stringify(body));
  const pv = useQuery({ queryKey: ["bundle-purchase-preview", key], enabled: open && body !== null && key !== "null" && rows.length > 0,
    queryFn: () => api.bundlePurchasePreview(JSON.parse(key) as BundlePurchaseBody), placeholderData: keepPreviousData, retry: false });
  const p = body ? pv.data : undefined;
  const byId = useMemo(() => new Map((p?.items ?? []).map((x) => [x.id, x])), [p]);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["bundle-purchase-preview"] }); qc.invalidateQueries({ queryKey: ["collection"] }); };
  const { running } = usePriceFetchJob(refresh);

  const missing = rows.filter((r) => byId.get(r.id)?.weight_source === "missing");
  const fetchable = [...new Set(missing.filter((r) => !r.manual && r.card_id).map((r) => r.card_id!))];
  const fetchMissing = useMutation({ mutationFn: () => api.fetchPrices({ cards: fetchable }), onSettled: () => qc.invalidateQueries({ queryKey: ["jobs"] }) });
  const saveUnit = useMutation({ mutationFn: ({ id, c }: { id: string; c: number }) => api.setUnitPrice(id, c), onSuccess: refresh });
  const confirm = useMutation({
    mutationFn: () => api.bundlePurchase(body!),
    onSuccess: (r) => { setResult(r); afterStackChange(qc); qc.invalidateQueries({ queryKey: ["stack-history"] }); },
  });
  const close = () => { const done = !!result; confirm.reset(); setResult(null); onClose(); if (done) onDone(); };
  const stale = key !== JSON.stringify(body) || pv.isFetching;
  const can = !!p && p.ok && !stale && !confirm.isPending && body !== null;

  return (
    <Modal open={open} onClose={close} title={`Bundle purchase · ${rows.length} stacks`}
      footer={result ? <Button onClick={close}>Close</Button> : <div className="flex flex-wrap items-center gap-2">
        <Button disabled={!can} onClick={() => confirm.mutate()}>{confirm.isPending ? "Saving…" : `Set costs for ${totalCents === null ? "…" : money(totalCents)}`}</Button>
        <Button variant="secondary" onClick={close}>Cancel</Button>
        {confirm.error && <span role="alert" className="text-sm text-danger">{(confirm.error as Error).message}</span>}
      </div>}>
      {result ? <div className="space-y-2 text-sm" role="status">
        <p className="text-ok">Cost set on {result.members.length} stacks from one payment of {money(result.total)}. Each change is in the stack's edit history (action "bundle") and can be restored.</p>
        <ul className="list-disc pl-5 text-muted">{result.members.map((m) => <li key={m.stack_id}>{m.name}: {money(m.per_copy)} per copy</li>)}</ul>
      </div> : <div className="space-y-4 text-sm">
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="Paid for the bundle (EUR)"><Input aria-label="Paid for the bundle" inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} placeholder="50.00" /></Field>
          <Field label="Date"><Input aria-label="Date" type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
          <Field label="Bought from"><Input aria-label="Source" maxLength={100} value={source} onChange={(e) => setSource(e.target.value)} placeholder="Vinted, shop, friend" /></Field>
          <Field label="Note"><Input aria-label="Note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
        </div>
        {missing.length > 0 && <div className="flex flex-wrap items-center gap-2 rounded border border-warn/40 p-2 text-warn" role="status">
          <span>{missing.length} item{missing.length === 1 ? "" : "s"} without a reference price: fetch it or type one.</span>
          {fetchable.length > 0 && <Button size="sm" variant="secondary" disabled={!!running || fetchMissing.isPending} onClick={() => fetchMissing.mutate()}>Fetch missing prices</Button>}
          {running && <span className="text-muted">Fetching… the table updates when it ends.</span>}
          {fetchMissing.error && <span role="alert" className="text-danger">{(fetchMissing.error as Error).message}</span>}
        </div>}
        <Table>
          <THead><Th>Item</Th><Th num>Copies</Th><Th num>Reference / copy (EUR)</Th><Th num>Real value</Th><Th num>Cost per copy</Th><Th>Existing cost</Th></THead>
          <tbody>{rows.map((r) => {
            const x = byId.get(r.id);
            const w = weights[r.id] ?? centsToInput(x?.weight);
            return <Tr key={r.id}>
              <Td>{r.name}{x?.errors.map((e, i) => !(x.weight_source === "missing") && <div key={i} className="text-xs text-danger">{e.msg}</div>)}</Td>
              <Td num>{r.quantity}</Td>
              <Td num><div className="flex items-center justify-end gap-2">
                <Input aria-label={`Reference price of ${r.name}`} className="w-24 text-right" inputMode="decimal" value={w} placeholder={x?.weight_source === "missing" ? "no price" : ""}
                  onChange={(e) => setWeights({ ...weights, [r.id]: e.target.value })} />
                {x && <Badge tone={x.weight_source === "missing" ? "warn" : x.weight_source === "manual" ? "accent" : "neutral"}>{SOURCE_LABEL[x.weight_source]}</Badge>}</div>
                {x?.weight_source === "missing" && r.manual && <div className="mt-1 flex items-center justify-end gap-2">
                  <Input aria-label={`Unit price of ${r.name}`} className="w-24 text-right" inputMode="decimal" value={unit[r.id] ?? ""} placeholder="unit price"
                    onChange={(e) => setUnit({ ...unit, [r.id]: e.target.value })} />
                  <Button size="sm" variant="secondary" disabled={parseEuros(unit[r.id] ?? "") === null || saveUnit.isPending}
                    aria-label={`Save price of ${r.name}`} onClick={() => saveUnit.mutate({ id: r.id, c: parseEuros(unit[r.id] ?? "")! })}>Save price</Button></div>}
              </Td>
              <Td num>{x?.weight_total == null ? "—" : money(x.weight_total)}</Td>
              <Td num className="font-medium">{x?.per_copy == null ? "—" : money(x.per_copy)}
                {!!x?.rounding && <div className="text-xs font-normal text-muted" title="Cost is stored per copy in whole cents">{x.rounding > 0 ? "+" : ""}{money(x.rounding)} rounding</div>}</Td>
              <Td className="text-muted">{x?.replaces != null ? <span className="text-warn">replaces {money(x.replaces, x.replaces_currency ?? "EUR")}</span> : "—"}</Td>
            </Tr>; })}</tbody>
        </Table>
        {saveUnit.error && <p role="alert" className="text-danger">{(saveUnit.error as Error).message}</p>}
        {pv.error && <p role="alert" className="text-danger">{(pv.error as Error).message}</p>}
        {p && p.reference_total != null && <div className="space-y-1" aria-label="Bundle summary">
          <p className="num">Real value {money(p.reference_total)} · paid {money(p.total)}
            {p.adjustment != null && <> · {p.adjustment >= 0 ? "saving" : "premium"} <span className="font-semibold">{money(Math.abs(p.adjustment))}</span>{p.adjustment_pct != null && ` (${Math.abs(p.adjustment_pct)} %)`}</>}</p>
          {(p.replaces ?? 0) > 0 && <p className="text-warn">{p.replaces} stack{p.replaces === 1 ? " has" : "s have"} a cost already: it is replaced (restorable from the edit history).</p>}
        </div>}
        {body === null && <p className="text-xs text-muted">Type what you paid for the whole bundle to see each item's cost.</p>}
      </div>}
    </Modal>);
}
