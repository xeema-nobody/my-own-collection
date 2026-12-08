import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, type MysteryCandidate, type MysteryProduct as Product } from "../../lib/api";
import { parseEuros } from "../../lib/money";
import { errorText } from "../QueryState";
import PhotosPanel from "./PhotosPanel";
import { AutoStartToggle, AUTOSTART_BLOCKED, startVintedRun, useAutoStart } from "./PublishQueue";
import { Badge, Button, Drawer, Field, Input, MoneyInput } from "../ui";
import { afterListingChange, afterStackChange } from "../../lib/invalidate";

const euros = (c: number) => (c / 100).toFixed(2);
const TONE = { active: "neutral", queued: "accent", listed: "ok", sold: "neutral" } as const;

function AddItems({ p }: { p: Product }) {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [qty, setQty] = useState<Record<string, string>>({});
  const cand = useQuery({ queryKey: ["mystery", p.id, "candidates", q], queryFn: () => api.mysteryCandidates(p.id, q) });
  const add = useMutation({ mutationFn: (c: MysteryCandidate) => api.mysteryAddItems(p.id, [{ source: c.source, stack_id: c.stack_id, quantity: Math.max(1, Math.min(c.free, parseInt(qty[c.stack_id] ?? "1", 10) || 1)) }]),
    onSuccess: () => { afterStackChange(qc); qc.invalidateQueries({ queryKey: ["mystery"] }); } });
  return (
    <section aria-label="Add items" className="space-y-2 border-t border-line pt-3">
      <h3 className="text-sm font-semibold">Add items</h3>
      <Input aria-label="Find items to add" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search Selling singles, deck cards, sealed, sleeves…" />
      {add.error && <p role="alert" className="text-sm text-danger">{errorText(add.error)}</p>}
      <ul className="max-h-60 divide-y divide-line overflow-y-auto rounded border border-line text-sm">
        {(cand.data ?? []).length === 0 && <li className="px-2 py-1 text-muted">Nothing to add.</li>}
        {(cand.data ?? []).map((c) => (
          <li key={`${c.source}:${c.stack_id}`} className="flex items-center justify-between gap-2 px-2 py-1">
            <span>{c.name} <span className="text-xs text-muted">{c.free} free · {money(c.unit_value)} each{c.source === "deck" ? " · deck card" : ""}</span></span>
            <span className="flex items-center gap-1">
              <Input aria-label={`Quantity of ${c.name}`} className="w-14" inputMode="numeric" value={qty[c.stack_id] ?? "1"} onChange={(e) => setQty({ ...qty, [c.stack_id]: e.target.value })} />
              <Button size="sm" variant="secondary" disabled={add.isPending} onClick={() => add.mutate(c)}>Add</Button>
            </span>
          </li>))}
      </ul>
    </section>);
}

/** One mystery product: contents, price and text, photos, Vinted queue, dissolve. */
export default function MysteryProduct({ id, onClose }: { id: string | null; onClose: () => void }) {
  const q = useQuery({ queryKey: ["mystery", id], queryFn: () => api.mysteryGet(id!), enabled: !!id });
  const p = q.data;
  return (
    <Drawer open={!!id} onClose={onClose} title={p ? p.title : "Mystery product"}>
      {q.isLoading && <p className="text-sm text-muted">Loading…</p>}
      {/* keyed: a reload of the product (new contents, redraft) resets the edit fields from it */}
      {p && <Body key={`${p.id}:${p.updated_at}`} p={p} onClose={onClose} />}
    </Drawer>);
}

function Body({ p, onClose }: { p: Product; onClose: () => void }) {
  const qc = useQueryClient();
  const id = p.id;
  const [title, setTitle] = useState(p.title);
  const [desc, setDesc] = useState(p.description);
  const [price, setPrice] = useState(euros(p.price));
  const [confirmDissolve, setConfirmDissolve] = useState(false);
  const [startNow, setStartNow] = useAutoStart();
  const [blocked, setBlocked] = useState(false);
  const done = () => { afterStackChange(qc); afterListingChange(qc); };
  const save = useMutation({ mutationFn: () => api.mysteryPatch(id, { title, description: desc, price: parseEuros(price, { positive: true }) ?? undefined }), onSuccess: done });
  const redraft = useMutation({ mutationFn: () => api.mysteryRedraft(id), onSuccess: done });
  const queue = useMutation({ mutationFn: async (republish: boolean = false) => { await api.mysteryPatch(id, { title, description: desc, price: parseEuros(price, { positive: true }) ?? undefined }); return api.mysteryQueue(id, republish); }, onSuccess: () => { done(); setBlocked(startNow ? !startVintedRun() : false); } });
  const remove = useMutation({ mutationFn: (i: Product["items"][number]) => api.mysteryRemoveItems(id, [{ source: i.source, stack_id: i.stack_id, quantity: 1 }]), onSuccess: done });
  const dissolve = useMutation({ mutationFn: () => api.mysteryDissolve(id), onSuccess: () => { done(); setConfirmDissolve(false); onClose(); } });
  const err = (save.error ?? redraft.error ?? queue.error ?? remove.error ?? dissolve.error) as Error | null;
  const editable = p.state === "active" || p.state === "listed";
  return (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <Badge tone={TONE[p.state]}>{p.state}</Badge><span className="text-muted">{p.type}</span>
            <span>Asking {money(p.price)}</span><span className="text-muted">contents {money(p.contents_value)}{p.ratio != null ? ` (${(p.ratio * 100).toFixed(0)} %)` : ""}</span>
            {p.url && <a className="text-xs text-accent" href={p.url} target="_blank" rel="noreferrer">Vinted</a>}
          </div>
          <section aria-label="Contents" className="space-y-1">
            <h3 className="text-sm font-semibold">Contents ({p.copies} item{p.copies === 1 ? "" : "s"})</h3>
            <ul className="divide-y divide-line rounded border border-line text-sm">
              {p.items.map((i) => (
                <li key={`${i.source}:${i.stack_id}`} className="flex items-center justify-between gap-2 px-2 py-1">
                  <span>{i.quantity} × {i.name}</span>
                  <span className="flex items-center gap-2 text-muted">{i.unit_value == null ? "no price" : `${money(i.unit_value)} each`}
                    {editable && <Button size="sm" variant="ghost" aria-label={`Take one ${i.name} out`} disabled={remove.isPending} onClick={() => remove.mutate(i)}>Take 1 out</Button>}</span>
                </li>))}
            </ul>
          </section>
          {editable && <AddItems p={p} />}
          <section aria-label="Listing" className="space-y-2 border-t border-line pt-3">
            <Field label="Title"><Input aria-label="Product title" value={title} disabled={!editable} maxLength={100} onChange={(e) => setTitle(e.target.value)} /></Field>
            <Field label="Description"><textarea aria-label="Product description" rows={7} disabled={!editable} maxLength={2000} value={desc} onChange={(e) => setDesc(e.target.value)}
              className="w-full rounded border border-line bg-surface px-2.5 py-1.5 text-sm text-fg" /></Field>
            <div className="flex flex-wrap items-end gap-3">
              <MoneyInput label="Price (€)" aria-label="Product price" className="w-28" value={price} disabled={!editable} onChange={setPrice} />
              {editable && <Button size="sm" variant="ghost" disabled={redraft.isPending} onClick={() => redraft.mutate()}>Redraft text from the contents</Button>}
            </div>
          </section>
          {p.state !== "sold" && <PhotosPanel id={p.id} mystery />}
          <div className="flex flex-wrap items-center gap-2">
            {editable && <Button size="sm" variant="secondary" disabled={save.isPending} onClick={() => save.mutate()}>Save</Button>}
            {editable && <Button size="sm" disabled={queue.isPending || p.photos === 0} onClick={() => queue.mutate(false)}>Queue for Vinted</Button>}
            {editable && p.url && <Button size="sm" variant="secondary" disabled={queue.isPending || p.photos === 0} onClick={() => queue.mutate(true)}>Republish on Vinted</Button>}
            {editable && <AutoStartToggle on={startNow} onChange={setStartNow} />}
            {blocked && <span role="status" className="text-xs text-warn">{AUTOSTART_BLOCKED}</span>}
            {editable && p.photos === 0 && <span className="text-xs text-muted">Add at least one photo to queue.</span>}
            {p.state === "queued" && <span className="text-xs text-muted">In the Vinted queue: cancel it (Settings, Data) to edit.</span>}
            {editable && <Button size="sm" variant="ghost" onClick={() => setConfirmDissolve(true)}>Dissolve</Button>}
          </div>
          {confirmDissolve && (
            <div role="group" aria-label="Dissolve" className="space-y-2 rounded border border-warn/40 bg-warn/10 p-2">
              <p className="text-xs">Dissolve moves all {p.copies} item{p.copies === 1 ? "" : "s"} back to their stacks (without a place) and deletes this product and its photos.</p>
              <div className="flex gap-2"><Button size="sm" disabled={dissolve.isPending} onClick={() => dissolve.mutate()}>Confirm dissolve</Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirmDissolve(false)}>Keep it</Button></div>
            </div>)}
          {err && <p role="alert" className="text-sm text-danger">{err.message}</p>}
        </div>);
}
