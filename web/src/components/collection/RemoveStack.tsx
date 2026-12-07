import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, money, type ExitReason, type Platform } from "../../lib/api";
import { parseEuros } from "../../lib/money";
import { PLATFORMS } from "./platforms";
import { Button, Field, Input, SegmentedControl, Select } from "../ui";

const REASONS: { value: ExitReason; label: string }[] = [
  { value: "sold", label: "Sold" }, { value: "gifted", label: "Gifted" }, { value: "removed", label: "Just remove" }];
const HINT: Partial<Record<ExitReason, string>> = {
  sold: "Keeps a record with the sale price.", gifted: "Keeps a record, no money.", removed: "Keeps a record (mistake, lost, other)." };

/** Take copies of a stack out of the collection. Always leaves a history row, so nothing disappears silently. */
export default function RemoveStack({ id, quantity, name, cost, own, onDone, copy, onSold }: {
  id: string; quantity: number; name: string; cost?: number | null; own?: boolean; onDone?: () => void;
  /** Remove exactly this copy of a multi-copy stack (the others stay, copies above renumber). `quantity` is then the stack's. */
  copy?: number;
  /** Receives the sale result instead of this component showing its own "Sold." notice (the parent outlives the removal). */
  onSold?: (r: { realised?: number | null; delist?: string[] }) => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<ExitReason>(own ? "gifted" : "sold");
  const [qty, setQty] = useState("1");
  const [price, setPrice] = useState("");
  const [note, setNote] = useState("");
  const [platform, setPlatform] = useState<Platform | "">("");
  const [fees, setFees] = useState("");
  const [ship, setShip] = useState("");
  const [done, setDone] = useState<{ realised?: number | null; delist?: string[] } | null>(null);
  const n = copy ? 1 : Math.min(Math.max(parseInt(qty, 10) || 1, 1), quantity);
  const m = useMutation({
    mutationFn: () => api.removeFromCollection(id, n, {
      reason, copy, note: note.trim() || null, price: reason === "sold" ? parseEuros(price) : null,
      platform: reason === "sold" && platform ? platform : null, fees: reason === "sold" ? parseEuros(fees) : null,
      shipping_paid: reason === "sold" ? parseEuros(ship) : null }),
    onSuccess: (r) => { const note = r.realised != null || (r.delist?.length ?? 0) > 0;
      if (note && onSold) onSold({ realised: r.realised, delist: r.delist });
      else if (note) setDone({ realised: r.realised, delist: r.delist }); qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["exits"] }); setOpen(false); if (!note) onDone?.(); },
  });
  if (done) return (
    <div className="space-y-1 rounded border border-line p-3 text-sm" role="status">
      <div>Sold.{done.realised != null && <> Realised <span className={done.realised >= 0 ? "text-ok" : "text-danger"}>{money(done.realised)}</span>.</>}</div>
      {(done.delist?.length ?? 0) > 0 && <div className="text-warn">Delist from: {done.delist!.join(", ")}.</div>}
      <Button size="sm" variant="secondary" onClick={() => { setDone(null); onDone?.(); }}>OK</Button>
    </div>);
  if (!open) return <Button variant="secondary" size="sm" aria-label={copy ? `Sell / remove copy ${copy}` : undefined} onClick={() => setOpen(true)}>Sell / remove</Button>;
  return (
    <form className="space-y-3 rounded border border-line p-3" aria-label="Remove from collection"
      onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
      <div className="text-sm font-medium">Remove {name}</div>
      <SegmentedControl label="Reason" value={reason} onChange={setReason} options={own ? REASONS.filter((r) => r.value !== "sold") : REASONS} />
      <p className="text-xs text-muted">{HINT[reason]}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {!copy && <Field label={`Copies (of ${quantity})`}>
          <Input aria-label="Copies" type="number" min={1} max={quantity} value={qty} onChange={(e) => setQty(e.target.value)} />
        </Field>}
        {reason === "sold" && <Field label="Sold for, per copy (EUR, optional)">
          <Input aria-label="Sale price" type="number" step="0.01" min="0" value={price} onChange={(e) => setPrice(e.target.value)} />
        </Field>}
      </div>
      {reason === "sold" && <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Platform"><Select aria-label="Platform" value={platform} onChange={(v) => setPlatform(v as Platform | "")} allLabel="Not recorded" options={PLATFORMS} /></Field>
        <Field label="Fees, whole sale (EUR)"><Input aria-label="Fees" type="number" step="0.01" min="0" value={fees} onChange={(e) => setFees(e.target.value)} /></Field>
        <Field label="Shipping paid (EUR)"><Input aria-label="Shipping paid" type="number" step="0.01" min="0" value={ship} onChange={(e) => setShip(e.target.value)} /></Field>
      </div>}
      {reason === "sold" && price.trim() !== "" && <p className="text-xs num" aria-label="You receive">
        You receive: <span className="font-semibold">{money((parseEuros(price) ?? 0) * n - (parseEuros(fees) ?? 0) - (parseEuros(ship) ?? 0))}</span>
        <span className="text-muted"> (price − fees − shipping; leave fees and shipping empty when the buyer pays them)</span></p>}
      {reason === "sold" && price.trim() !== "" && cost != null && cost > 0 && <p className="text-xs text-muted num">
        Realised if sold: {money((parseEuros(price) ?? 0) * n - (parseEuros(fees) ?? 0) - (parseEuros(ship) ?? 0) - Math.round(cost / quantity) * n)}</p>}
      <Field label="Note (optional)"><Input aria-label="Note" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Who / where" /></Field>
      {copy && quantity > 1 && <p className="text-xs text-muted">Only this copy leaves, with its listing and photos. The other copies stay on the list.</p>}
      {n >= quantity && <p className="text-xs text-warn">This removes the whole stack.</p>}
      {m.error && <p role="alert" className="text-sm text-danger">{(m.error as Error).message}</p>}
      <div className="flex gap-2">
        <Button type="submit" disabled={m.isPending}>{reason === "sold" ? "Mark sold" : reason === "gifted" ? "Mark gifted" : "Remove"}{n > 1 ? ` (${n})` : ""}</Button>
        <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </form>);
}

export const exitLabel = (r: ExitReason) => r === "opened" ? "Opened" : REASONS.find((x) => x.value === r)?.label ?? r;

