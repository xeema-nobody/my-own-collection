import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, copyStatus, money, photoUrl, type Listing, type Photo, type Platform, type SaleStatus, type StackSale } from "../../lib/api";
import { PLATFORMS, PLATFORM_LABEL } from "./platforms";
import RemoveStack from "./RemoveStack";
import { Badge, Button, Field, Input, Select } from "../ui";

export { PLATFORMS, PLATFORM_LABEL };
export const STATUS_LABEL: Record<SaleStatus, string> = {
  none: "Not for sale", ready: "Ready to list", listed: "Listed", reserved: "Reserved", withdrawn: "Withdrawn" };

const ORDER: SaleStatus[] = ["listed", "reserved", "ready", "withdrawn"];
const SHORT: Record<SaleStatus, string> = { none: "not for sale", ready: "ready", listed: "listed", reserved: "reserved", withdrawn: "withdrawn" };

/** Small badge for the list; nothing for "not for sale". A stack of several copies shows its mix: "1 listed, 1 ready". */
export function SaleBadge({ sale }: { sale?: StackSale | null }) {
  if (!sale || sale.status === "none") return null;
  const statuses = Object.values(sale.copies ?? {});
  const where = sale.status === "listed" ? ` · ${[...new Set(sale.listings.map((l) => PLATFORM_LABEL[l.platform]))].join(", ")}` : "";
  if (statuses.length > 1) {
    const parts = ORDER.map((s) => [s, statuses.filter((x) => x === s).length] as const).filter(([, n]) => n > 0).map(([s, n]) => `${n} ${SHORT[s]}`);
    return <Badge>{parts.join(", ")}{where}</Badge>;
  }
  return <Badge>{STATUS_LABEL[sale.status]}{where}</Badge>;
}

type Draft = { platform: Platform; price: string; date: string; url: string; notes: string; shipping: string };
const blank = (): Draft => ({ platform: "vinted", price: "", date: new Date().toISOString().slice(0, 10), url: "", notes: "", shipping: "" });
const toDraft = (l: Listing): Draft => ({ platform: l.platform, price: String(l.asking_price / 100), date: l.listed_at ?? "", url: l.url ?? "",
  notes: l.notes ?? "", shipping: l.shipping == null ? "" : String(l.shipping / 100) });
const cents = (v: string) => Math.round(+v.replace(",", ".") * 100);

const VINTED_STATE: Record<string, string> = { confirmed: "Waiting for the Claude session", publishing: "Claude is publishing it now", published: "Published", failed: "Failed" };

/** Vinted publish state of one stack + the button that opens the Publish table (the per-item confirm there is the only approval). */
function VintedPublish({ id, link, onPublish, label = "" }: { id: string; link: string | null; onPublish: (id: string) => void; label?: string }) {
  const q = useQuery({ queryKey: ["publish-queue", "stack", id], refetchInterval: 5000, queryFn: () => api.publishQueue(undefined, id) });
  const qc = useQueryClient();
  const [ask, setAsk] = useState(false);
  const last = [...(q.data ?? [])].filter((e) => e.state !== "cancelled" && e.state !== "removed").pop();
  const rm = useMutation({
    mutationFn: () => api.publishRemoveVinted(id),
    onSuccess: () => { setAsk(false); qc.invalidateQueries({ queryKey: ["publish-queue"] }); qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["sales"] }); },
  });
  const busy = !!last && (last.state === "confirmed" || last.state === "publishing");
  const url = last?.state === "published" ? last.url : link;
  const canRemove = !busy && (!!link || last?.state === "published" || last?.state === "failed");
  return (
    <div className="space-y-1 border-t border-line pt-2" aria-label={`Vinted publish${label}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div><span className="font-medium">Vinted</span> <span role="status" className="text-muted">{last ? VINTED_STATE[last.state] : link ? "Listed" : "Not published"}
          {last?.mode === "update" && busy ? " (update)" : ""}</span>
          {url && /^https?:/.test(url) && <> · <a className="text-accent hover:underline" href={url} target="_blank" rel="noreferrer">Vinted item</a></>}</div>
        <Button size="sm" disabled={busy} aria-label={`${link ? "Update on Vinted" : "Publish on Vinted"}${label}`} onClick={() => onPublish(id)}>{link ? "Update on Vinted" : "Publish on Vinted"}</Button>
      </div>
      {canRemove && <div className="flex flex-wrap items-center gap-2">
        {!ask ? <Button variant="secondary" size="sm" aria-label={`Remove Vinted record${label}`} onClick={() => setAsk(true)}>Remove Vinted record</Button> : <>
          <span className="text-xs text-warn">Forget this Vinted publication here? Nothing changes on Vinted.</span>
          <Button variant="danger" size="sm" disabled={rm.isPending} onClick={() => rm.mutate()}>Yes, remove</Button>
          <Button variant="ghost" size="sm" onClick={() => setAsk(false)}>Keep</Button></>}
      </div>}
      {rm.error && <p role="alert" className="text-xs text-danger">{(rm.error as Error).message}</p>}
      {last?.state === "failed" && last.error && <p className="text-xs text-danger">{last.error}</p>}
      <p className="text-xs text-muted">Opens the Publish table: you confirm the title, price and photos there; nothing is sent before that.</p>
    </div>);
}

type SoldInfo = { realised?: number | null; delist?: string[] };

/** Sale state of one copy (or of the whole stack when it has a single copy): status, listings per platform, Vinted publish. */
function CopySale({ id, copy, quantity = 1, name, status: cur, listings, thumbs, onPublish, onSold }: {
  id: string; copy?: number; quantity?: number; name: string; status: SaleStatus; listings: Listing[]; thumbs?: string[];
  onPublish?: (id: string) => void; onSold?: (r: SoldInfo) => void }) {
  const qc = useQueryClient();
  const sfx = copy ? ` copy ${copy}` : "";
  const [edit, setEdit] = useState(false);
  const [status, setStatus] = useState<SaleStatus>(cur);
  const [rows, setRows] = useState<Draft[]>(listings.map(toDraft));
  const m = useMutation({
    mutationFn: () => api.setSale(id, { copy, status, listings: status === "none" ? [] : rows.map((d) => ({
      platform: d.platform, asking_price: cents(d.price), currency: "EUR", listed_at: d.date || null, url: d.url.trim() || null,
      notes: d.notes.trim() || null, shipping: d.shipping.trim() === "" ? null : cents(d.shipping) })) }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["sales"] }); setEdit(false); },
  });
  const upd = (i: number, p: Partial<Draft>) => setRows(rows.map((r, j) => j === i ? { ...r, ...p } : r));
  const valid = status !== "listed" || (rows.length > 0 && rows.every((r) => r.price.trim() !== "" && cents(r.price) >= 0));
  const open = () => { setStatus(cur); setRows(listings.map(toDraft)); setEdit(true); };
  const itemId = copy ? `${id}#${copy}` : id;     // queue id of this publication
  return (
    <section className={copy ? "space-y-2 rounded-lg border border-line p-3" : "space-y-2 border-t border-line pt-3"} aria-label={copy ? `Copy ${copy} sale` : "Sale status"}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">{copy ? `Copy ${copy}` : "Sale"}</h3>
        <Button variant="secondary" size="sm" aria-label={`${edit ? "Cancel" : "Edit sale"}${sfx}`} aria-expanded={edit} onClick={() => edit ? setEdit(false) : open()}>{edit ? "Cancel" : "Edit sale"}</Button>
      </div>
      {!!thumbs?.length && <div className="flex gap-1" aria-label={`Photos${sfx}`}>
        {thumbs.slice(0, 4).map((t) => <img key={t} src={photoUrl(t, "thumb")} alt="" className="h-12 w-9 rounded border border-line object-cover" />)}
        {thumbs.length > 4 && <span className="self-center text-xs text-muted">+{thumbs.length - 4}</span>}</div>}
      {copy && !thumbs?.length && <p className="text-xs text-warn">No photos for this copy yet: add some under Photos before publishing it.</p>}
      {!edit && <div className="space-y-1 text-muted">
        <div>{STATUS_LABEL[cur]}</div>
        {listings.map((l, i) => <div key={i} className="num">{PLATFORM_LABEL[l.platform]} · {money(l.asking_price, l.currency)}/ea
          {l.listed_at ? ` · since ${l.listed_at}` : ""}{l.url && /^https?:/.test(l.url) ? <> · <a className="text-accent hover:underline" href={l.url} target="_blank" rel="noreferrer">link</a></> : null}</div>)}
      </div>}
      {!edit && onPublish && <VintedPublish id={itemId} label={sfx} link={listings.find((l) => l.platform === "vinted" && l.url)?.url ?? null} onPublish={onPublish} />}
      {edit && <div className="space-y-3">
        <Select aria-label={`Sale status${sfx}`} value={status} onChange={(v) => setStatus(v as SaleStatus)}
          options={(Object.keys(STATUS_LABEL) as SaleStatus[]).map((s) => ({ value: s, label: STATUS_LABEL[s] }))} />
        {status === "listed" && <>
          {rows.map((r, i) => <div key={i} className="grid gap-2 rounded border border-line p-2 sm:grid-cols-3">
            <Field label="Platform"><Select aria-label={`Platform ${i + 1}${sfx}`} value={r.platform} onChange={(v) => upd(i, { platform: v as Platform })} options={PLATFORMS} /></Field>
            <Field label="Asking per copy (EUR)"><Input aria-label={`Asking price ${i + 1}${sfx}`} type="number" step="0.01" min="0" value={r.price} onChange={(e) => upd(i, { price: e.target.value })} /></Field>
            <Field label="Listed on"><Input aria-label={`Listed on ${i + 1}${sfx}`} type="date" value={r.date} onChange={(e) => upd(i, { date: e.target.value })} /></Field>
            <Field label="Link"><Input aria-label={`Link ${i + 1}${sfx}`} value={r.url} placeholder="https://" onChange={(e) => upd(i, { url: e.target.value })} /></Field>
            <Field label="Shipping assumed (EUR)"><Input aria-label={`Shipping ${i + 1}${sfx}`} type="number" step="0.01" min="0" value={r.shipping} onChange={(e) => upd(i, { shipping: e.target.value })} /></Field>
            <Field label="Notes"><Input aria-label={`Notes ${i + 1}${sfx}`} maxLength={300} value={r.notes} onChange={(e) => upd(i, { notes: e.target.value })} /></Field>
            <Button type="button" variant="ghost" size="sm" onClick={() => setRows(rows.filter((_, j) => j !== i))}>Remove listing</Button>
          </div>)}
          <Button type="button" variant="secondary" size="sm" aria-label={`Add listing${sfx}`} onClick={() => setRows([...rows, blank()])}>Add listing</Button>
        </>}
        {status === "none" && listings.length > 0 && <p className="text-xs text-warn">{copy ? "This copy's listings are cleared." : "Listings of this stack are cleared."}</p>}
        {m.error && <p role="alert" className="text-danger">{(m.error as Error).message}</p>}
        <Button disabled={!valid || m.isPending} aria-label={`Save sale${sfx}`} onClick={() => m.mutate()}>Save sale</Button>
      </div>}
      {copy && onSold && !edit && <RemoveStack id={id} quantity={quantity} copy={copy} name={`${name} (copy ${copy})`} onSold={onSold} />}
    </section>);
}

/** Sale state of a stack. One copy: a single block. Several copies: one block per copy (own status, listings, Vinted
 *  publication, photos and Sell / remove); the list row shows the combined status. */
export default function SalePanel({ id, sale, quantity = 1, name = "card", onPublish }: {
  id: string; sale?: StackSale | null; quantity?: number; name?: string; onPublish?: (itemId: string) => void }) {
  const [sold, setSold] = useState<SoldInfo | null>(null);
  const photos = useQuery({ queryKey: ["photos", id], enabled: quantity > 1, queryFn: () => api.photos(id) }).data;
  const cur: StackSale = sale ?? { status: "none", listings: [] };
  if (quantity <= 1) return <CopySale id={id} name={name} status={cur.status} listings={cur.listings} onPublish={onPublish} />;
  const mine = (c: number) => cur.listings.filter((l) => (l.copy ?? 1) === c);
  const covers = (c: number) => (Array.isArray(photos) ? photos : []).filter((p: Photo) => (p.copy ?? 1) === c).map((p) => p.id);
  return (
    <section className="space-y-2 border-t border-line pt-3 text-sm" aria-label="Sale status">
      <h3 className="font-medium">Sale · {quantity} copies</h3>
      {sold && <div className="space-y-1 rounded border border-line p-3" role="status">
        <div>Sold.{sold.realised != null && <> Realised <span className={sold.realised >= 0 ? "text-ok" : "text-danger"}>{money(sold.realised)}</span>.</>}</div>
        {(sold.delist?.length ?? 0) > 0 && <div className="text-warn">Delist from: {sold.delist!.join(", ")}. The other copies stay on the list; copies above the sold one moved down a number.</div>}
        <Button size="sm" variant="secondary" onClick={() => setSold(null)}>OK</Button></div>}
      {Array.from({ length: quantity }, (_, k) => k + 1).map((c) => (
        <CopySale key={c} id={id} copy={c} quantity={quantity} name={name} status={copyStatus(cur, c)} listings={mine(c)} thumbs={covers(c)} onPublish={onPublish} onSold={setSold} />))}
    </section>);
}
