import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, type DeckLevel, type DeckListing, type ListingKind } from "../../lib/api";
import { parseEuros } from "../../lib/money";
import PhotosPanel from "../collection/PhotosPanel";
import { AutoStartToggle, AUTOSTART_BLOCKED, startVintedRun, useAutoStart } from "../collection/PublishQueue";
import { Badge, Button, Checkbox, Field, Input, MoneyInput, Select } from "../ui";

const KINDS: { value: ListingKind; label: string }[] = [{ value: "single", label: "One deck" }, { value: "bundle", label: "Bundle of 2-3 decks" }, { value: "mystery", label: "Mystery deck" }];
const LEVELS: DeckLevel[] = ["beginner", "intermediate", "advanced"];
const euros = (c: number) => (c / 100).toFixed(2);

function Settings() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["deck-sale-settings"], queryFn: api.deckSaleSettings });
  const [f, setF] = useState<Record<string, string> | null>(null);
  const cur = f ?? (q.data ? { factor: String(q.data.factor), b: euros(q.data.floor_beginner), i: euros(q.data.floor_intermediate), a: euros(q.data.floor_advanced) } : null);
  const save = useMutation({ mutationFn: () => api.deckSaleSettingsPut({ factor: parseFloat(cur!.factor.replace(",", ".")), floor_beginner: parseEuros(cur!.b)!, floor_intermediate: parseEuros(cur!.i)!, floor_advanced: parseEuros(cur!.a)! }),
    onSuccess: () => { setF(null); qc.invalidateQueries({ queryKey: ["deck-sale-settings"] }); } });
  if (!cur) return null;
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...cur, [k]: e.target.value });
  const setMoney = (k: string) => (v: string) => setF({ ...cur, [k]: v });
  return (
    <section aria-label="Price settings" className="space-y-2 rounded border border-line p-3">
      <p className="text-sm text-muted">Suggested price = the higher of <b>sum of card values × factor</b> and the <b>floor</b> of the deck level, rounded up to the euro.</p>
      <div className="grid items-end gap-3 sm:grid-cols-5">
        <Field label="Factor"><Input aria-label="Factor" value={cur.factor} onChange={set("factor")} /></Field>
        <MoneyInput label="Floor beginner (€)" aria-label="Floor beginner" value={cur.b} onChange={setMoney("b")} />
        <MoneyInput label="Floor intermediate (€)" aria-label="Floor intermediate" value={cur.i} onChange={setMoney("i")} />
        <MoneyInput label="Floor advanced (€)" aria-label="Floor advanced" value={cur.a} onChange={setMoney("a")} />
        <Button variant="secondary" disabled={!f || save.isPending} onClick={() => save.mutate()}>Save prices</Button>
      </div>
      {save.error && <p role="alert" className="text-sm text-danger">{(save.error as Error).message}</p>}
    </section>);
}

function Create() {
  const qc = useQueryClient();
  const decks = useQuery({ queryKey: ["decks", "list"], queryFn: api.decks });
  const [kind, setKind] = useState<ListingKind>("single");
  const [ids, setIds] = useState<string[]>([]);
  const [level, setLevel] = useState<DeckLevel>("beginner");
  const [discount, setDiscount] = useState("10");
  const make = useMutation({ mutationFn: () => api.deckListingCreate({ kind, deck_ids: kind === "mystery" ? [] : ids, level: kind === "mystery" ? level : undefined, discount_pct: Number(discount) }),
    onSuccess: () => { setIds([]); qc.invalidateQueries({ queryKey: ["deck-listings"] }); } });
  const ready = (decks.data ?? []).filter((d) => d.ready);
  const toggle = (id: string) => setIds((cur) => cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id].slice(0, kind === "single" ? 1 : 3));
  const ok = kind === "mystery" || (kind === "single" ? ids.length === 1 : ids.length >= 2);
  return (
    <section aria-label="New listing" className="space-y-2 rounded border border-line p-3">
      <div className="grid items-end gap-3 sm:grid-cols-4">
        <Field label="Listing"><Select aria-label="Listing kind" value={kind} onChange={(v) => { setKind(v as ListingKind); setIds([]); }} options={KINDS} /></Field>
        {kind === "mystery" && <Field label="Level of the random deck"><Select aria-label="Mystery level" value={level} onChange={(v) => setLevel(v as DeckLevel)} options={LEVELS.map((v) => ({ value: v, label: v }))} /></Field>}
        {kind === "bundle" && <Field label="Bundle discount %"><Input aria-label="Bundle discount" type="number" min={0} max={50} value={discount} onChange={(e) => setDiscount(e.target.value)} /></Field>}
        <Button disabled={!ok || make.isPending} onClick={() => make.mutate()}>Draft listing</Button>
      </div>
      {kind !== "mystery" && (ready.length === 0 ? <p className="text-sm text-muted">No ready decks yet.</p> :
        <div className="grid gap-1 sm:grid-cols-2">{ready.map((d) => (
          <Checkbox key={d.id} label={<span>{d.name} <span className="text-xs text-muted">{d.level} · {d.estimate.value == null ? "no price" : money(d.estimate.value)}</span>
            {d.has_own && <span className="text-xs text-warn"> · uses an own card: move it to Selling first</span>}</span>}
            disabled={!!d.has_own} checked={ids.includes(d.id)} onChange={() => toggle(d.id)} />))}</div>)}
      {kind === "mystery" && <p className="text-xs text-muted">The deck is drawn at random from decks marked random-eligible at this level when you mark the listing sold.</p>}
      {make.error && <p role="alert" className="text-sm text-danger">{(make.error as Error).message}</p>}
    </section>);
}

function Row({ l }: { l: DeckListing }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState(l.title);
  const [desc, setDesc] = useState(l.description);
  const [price, setPrice] = useState(euros(l.price));
  const [sold, setSold] = useState(false);
  const [sp, setSp] = useState(euros(l.price));
  const [fees, setFees] = useState("");
  const [ship, setShip] = useState("");
  const [startNow, setStartNow] = useAutoStart();
  const [blocked, setBlocked] = useState(false);
  const done = () => qc.invalidateQueries({ queryKey: ["deck-listings"] });
  const save = useMutation({ mutationFn: () => api.deckListingPatch(l.id, { title, description: desc, price: parseEuros(price)! }), onSuccess: done });
  const redraft = useMutation({ mutationFn: () => api.deckListingRedraft(l.id), onSuccess: (r) => { setTitle(r.title); setDesc(r.description); setPrice(euros(r.price)); done(); } });
  const queue = useMutation({ mutationFn: async (republish: boolean = false) => { await api.deckListingPatch(l.id, { title, description: desc, price: parseEuros(price)! }); return api.deckListingQueue(l.id, republish); }, onSuccess: () => { done(); setBlocked(startNow ? !startVintedRun() : false); } });
  const del = useMutation({ mutationFn: () => api.deckListingDelete(l.id), onSuccess: done });
  const sell = useMutation({ mutationFn: () => api.deckListingSell(l.id, { price: parseEuros(sp)!, fees: fees ? parseEuros(fees)! : undefined, shipping_paid: ship ? parseEuros(ship)! : undefined }),
    onSuccess: () => { done(); qc.invalidateQueries({ queryKey: ["decks"] }); qc.invalidateQueries({ queryKey: ["deck-cards"] }); } });
  const draft = l.state === "draft";
  const err = (save.error ?? redraft.error ?? queue.error ?? del.error ?? sell.error) as Error | null;
  const names = l.kind === "mystery" ? `Mystery (${l.level})` : l.decks.map((d) => d.name).join(" + ");
  return (
    <article aria-label={`Listing ${l.title}`} className="space-y-2 rounded border border-line p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-sm font-medium">{names} <span className="text-xs text-muted">{l.kind}{l.kind === "bundle" ? ` · ${l.discount_pct}% off` : ""} · category {l.category}</span></div>
        <div className="flex items-center gap-2"><Badge tone={l.state === "listed" ? "ok" : "neutral"}>{l.state}</Badge>{l.url && <a className="text-xs text-accent" href={l.url} target="_blank" rel="noreferrer">Vinted</a>}</div>
      </div>
      <Field label="Title"><Input aria-label="Listing title" value={title} disabled={!draft} maxLength={100} onChange={(e) => setTitle(e.target.value)} /></Field>
      <Field label="Description (drafted from the deck, edit freely)"><textarea aria-label="Listing description" rows={7} disabled={!draft} maxLength={2000} value={desc} onChange={(e) => setDesc(e.target.value)}
        className="w-full rounded border border-line bg-surface px-2.5 py-1.5 text-sm text-fg" /></Field>
      <div className="flex flex-wrap items-end gap-3">
        <MoneyInput label="Price (€)" aria-label="Listing price" className="w-28" value={price} disabled={!draft} onChange={setPrice} />
        {draft && <Button size="sm" variant="ghost" disabled={redraft.isPending} onClick={() => redraft.mutate()}>Redraft text and price from the decks</Button>}
      </div>
      {draft && <PhotosPanel id={l.id} listing />}
      <div className="flex flex-wrap items-center gap-2">
        {draft && <Button size="sm" variant="secondary" disabled={save.isPending} onClick={() => save.mutate()}>Save</Button>}
        {draft && <Button size="sm" disabled={queue.isPending || l.photos === 0} onClick={() => queue.mutate(false)}>Queue for Vinted</Button>}
        {draft && l.url && <Button size="sm" variant="secondary" disabled={queue.isPending || l.photos === 0} onClick={() => queue.mutate(true)}>Republish on Vinted</Button>}
        {draft && <AutoStartToggle on={startNow} onChange={setStartNow} />}
        {blocked && <span role="status" className="text-xs text-warn">{AUTOSTART_BLOCKED}</span>}
        {draft && l.photos === 0 && <span className="text-xs text-muted">Add at least one photo to queue.</span>}
        {l.state !== "sold" && <Button size="sm" variant="secondary" onClick={() => setSold((v) => !v)}>Mark sold</Button>}
        {draft && <Button size="sm" variant="ghost" disabled={del.isPending} onClick={() => del.mutate()}>Delete listing</Button>}
      </div>
      {sold && (
        <div role="group" aria-label="Sale" className="space-y-2 rounded border border-warn/40 bg-warn/10 p-2">
          <p className="text-xs">Selling uses up the deck{l.kind === "single" ? "" : "s"}: its reserved cards leave Deck cards for good{l.kind === "mystery" ? " (a random eligible deck is drawn)" : ""}.</p>
          <div className="flex flex-wrap items-end gap-3">
            <MoneyInput label="Sold for (€)" aria-label="Sold price" className="w-24" value={sp} onChange={setSp} />
            <MoneyInput label="Fees (€)" aria-label="Sale fees" className="w-20" value={fees} onChange={setFees} />
            <MoneyInput label="Shipping paid (€)" aria-label="Sale shipping" className="w-20" value={ship} onChange={setShip} />
            <Button size="sm" disabled={sell.isPending} onClick={() => sell.mutate()}>Confirm sale</Button>
          </div>
          {sell.data && <p role="status" className="text-sm">Sold {sell.data.decks.join(", ")}: {sell.data.cards_consumed} cards used, realised {money(sell.data.realised)}.</p>}
        </div>)}
      {err && <p role="alert" className="text-sm text-danger">{err.message}</p>}
    </article>);
}

/** Sell decks on Vinted (8e): listings (single / bundle / mystery), photos, price, queue, sale. */
export default function SellDecks() {
  const list = useQuery({ queryKey: ["deck-listings"], queryFn: api.deckListings });
  const exits = useQuery({ queryKey: ["deck-listings", "exits"], queryFn: api.deckExits });
  const open = (list.data ?? []).filter((l) => l.state !== "sold");
  return (
    <div className="space-y-4">
      <Settings />
      <Create />
      <div className="space-y-3">{open.length === 0 ? <p className="text-sm text-muted">No open listings.</p> : open.map((l) => <Row key={l.id} l={l} />)}</div>
      <section aria-label="Sold decks" className="space-y-1">
        <h2 className="text-sm font-semibold">Sold decks</h2>
        {(exits.data ?? []).length === 0 ? <p className="text-sm text-muted">Nothing sold yet.</p> :
          <ul className="text-sm">{(exits.data ?? []).map((e) => (
            <li key={e.id}>{e.date} · {e.decks.map((d) => d.name).join(" + ")} · {money(e.price)} → realised {money(e.realised)} <span className="text-xs text-muted">({e.platform})</span></li>))}</ul>}
      </section>
    </div>);
}
