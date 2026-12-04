import { Fragment, useRef, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, money } from "../lib/api";
import { CONDITIONS } from "../lib/scan";
import { QueryError } from "../components/QueryState";
import ScanSession from "../components/scan/ScanSession";
import PhoneLink from "../components/scan/PhoneLink";
import AddFromSet from "../components/deck/AddFromSet";
import OwnershipSwitch from "../components/OwnershipSwitch";
import { BulkMoveOwnership, MoveOwnership } from "../components/MoveOwnership";
import type { OwnershipScope } from "../lib/ownership";
import { BulkMoveToPlace } from "../components/MoveToPlace";
import PlaceChips from "../components/PlaceChips";
import OwnedBadge from "../components/OwnedBadge";
import { groupOf, placeOptions, usePlaces } from "../lib/place";
import { Badge, Button, Card, Checkbox, Drawer, EmptyState, Input, Kpi, Pagination, Select, Skeleton, SortTh, Stepper, Table, THead, Td, Th, Tr } from "../components/ui";

type Sort = "added" | "value" | "unit" | "qty" | "name" | "set" | "place";

/** Deck cards: bulk / promo cards kept for decks. Separate from the collection: no collection value, no P/L, no selling. */
export default function DeckCards() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [set, setSet] = useState("");
  const [rarity, setRarity] = useState("");
  const [supertype, setSupertype] = useState("");
  const [copies, setCopies] = useState("");
  const [resv, setResv] = useState("");
  const [own, setOwn] = useState<OwnershipScope>("selling");
  const [place, setPlace] = useState("");
  const [inOwn, setInOwn] = useState("");
  const [group, setGroup] = useState(false);
  const places = usePlaces();
  const rowInfo = useRef(new Map<string, { quantity: number; name: string }>());
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [sort, setSort] = useState<Sort>("added");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(50);
  const [phoneOpen, setPhoneOpen] = useState(false);
  const [setOpen, setSetOpen] = useState(false);
  const [added, setAdded] = useState("");
  const [sel, setSel] = useState<any>(null);
  const params = { q: q.trim() || undefined, set: set || undefined, rarity: rarity || undefined, supertype: supertype || undefined,
    copies_min: copies ? Number(copies) : undefined, reservation: resv || undefined, ownership: own, place: place || undefined, in_own: inOwn || undefined, ...(group ? { sort: "place", order: "asc" } : { sort, order }), page, page_size: size };
  const facets = useQuery({ queryKey: ["deck-cards", "facets", own], queryFn: () => api.deckCardsFacets(own), staleTime: 30_000 });
  const list = useQuery({ queryKey: ["deck-cards", "list", params], queryFn: () => api.deckCards(params), placeholderData: keepPreviousData });
  const calc = useMutation({ mutationFn: () => api.deckCardsCalculatePrices(true),
    onSuccess: () => { for (const ms of [4000, 12000, 30000, 60000]) setTimeout(() => qc.invalidateQueries({ queryKey: ["deck-cards"] }), ms); } });
  const pool = list.data?.pool;
  const items = list.data?.items ?? [];
  items.forEach((x: any) => rowInfo.current.set(x.id, { quantity: x.quantity, name: `${x.card?.name ?? x.card_id}` }));
  const allOnPage = items.length > 0 && items.every((x: any) => picked.has(x.id));
  const togglePage = () => setPicked((p) => { const n = new Set(p); items.forEach((x: any) => allOnPage ? n.delete(x.id) : n.add(x.id)); return n; });
  const total = list.data?.total ?? 0;
  // every stack matching the current filters, past the page: fetched in pages of 200
  const pickAll = useMutation({ mutationFn: async () => {
    const { page: _p, page_size: _s, ...rest } = params;
    const ids: string[] = [];
    for (let pg = 1; ids.length < total; pg++) {
      const r = await api.deckCards({ ...rest, page: pg, page_size: 200 });
      if (!r.items.length) break;
      r.items.forEach((x: any) => { rowInfo.current.set(x.id, { quantity: x.quantity, name: `${x.card?.name ?? x.card_id}` }); ids.push(x.id); });
    }
    return ids; },
    onSuccess: (ids) => setPicked(new Set(ids)) });
  const dirty = !!(q || set || rarity || supertype || copies || resv || place || inOwn);
  const sortBy = (k: Sort) => { if (k === sort) setOrder(order === "asc" ? "desc" : "asc"); else { setSort(k); setOrder(k === "name" || k === "set" ? "asc" : "desc"); } setPage(1); };
  const th = (label: string, k: Sort, num?: boolean) => <SortTh label={label} num={num} active={sort === k} dir={order} onSort={() => sortBy(k)} />;
  const f = <T,>(fn: (v: T) => void) => (v: T) => { fn(v); setPage(1); };
  const done = () => { qc.invalidateQueries({ queryKey: ["deck-cards"] }); qc.invalidateQueries({ queryKey: ["collection"] }); setSel(null); };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><h1 className="text-xl font-semibold">Deck cards</h1>
          <p className="text-sm text-muted">Cards kept for building decks. Not part of the collection: no collection value, no P/L, no selling as singles.</p></div>
        <div className="flex flex-wrap items-center gap-2">
          <OwnershipSwitch value={own} onChange={(v) => { setOwn(v); setPicked(new Set()); setPage(1); }} />
          <Button variant="secondary" disabled={calc.isPending} onClick={() => calc.mutate()}>Calculate prices</Button>
          <Button variant="secondary" onClick={() => setSetOpen(true)}>Add from set</Button>
          <Button onClick={() => setPhoneOpen(true)}>Add by scanning</Button></div>
      </div>
      {added && <p role="status" className="text-sm text-muted">{added}</p>}
      {calc.isSuccess && <p role="status" className="text-sm text-muted">Fetching catalog prices for the cards without one. The list refreshes as they arrive.</p>}
      {calc.error && <p role="alert" className="text-sm text-danger">{(calc.error as Error).message}</p>}
      {pool && <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label={own === "own" ? "Own deck-card value" : own === "selling" ? "Selling deck-card value" : "Deck-pool value"} value={money(pool.value)} hint={pool.unpriced > 0 ? `${pool.unpriced} stack${pool.unpriced === 1 ? "" : "s"} without a price: press Calculate prices` : undefined} />
        <Kpi label="Cards" value={pool.cards} />
        <Kpi label="Distinct prints" value={pool.stacks} />
      </div>}
      <div className="flex flex-wrap items-end gap-2">
        <div className="w-56"><Input aria-label="Search deck cards" placeholder="Search name or set" value={q} onChange={(e) => f(setQ)(e.target.value)} /></div>
        <div className="w-48"><Select aria-label="Set" value={set} onChange={f(setSet)} allLabel="All sets" options={(facets.data?.sets ?? []).map((s) => ({ value: s.value, label: `${s.label ?? s.value} (${s.count})` }))} /></div>
        <div className="w-40"><Select aria-label="Rarity" value={rarity} onChange={f(setRarity)} allLabel="Any rarity" options={(facets.data?.rarities ?? []).map((s) => ({ value: s.value, label: s.value }))} /></div>
        <div className="w-40"><Select aria-label="Supertype" value={supertype} onChange={f(setSupertype)} allLabel="Any supertype" options={(facets.data?.supertypes ?? []).map((s) => ({ value: s, label: s }))} /></div>
        <div className="w-36"><Select aria-label="Owned copies" value={copies} onChange={f(setCopies)} allLabel="Any copies" options={[2, 3, 4].map((n) => ({ value: String(n), label: `${n}+ copies` }))} /></div>
        <div className="w-36"><Select aria-label="Reservation" value={resv} onChange={f(setResv)} allLabel="Free + reserved" options={[{ value: "free", label: "Free only" }, { value: "reserved", label: "Reserved only" }]} /></div>
        <div className="w-48"><Select aria-label="Place" value={place} onChange={f(setPlace)} allLabel="Any place" options={[{ value: "none", label: "No place" }, ...placeOptions(places.data ?? [])]} /></div>
        <div className="w-44"><Select aria-label="In own collection" value={inOwn} onChange={f(setInOwn)} allLabel="Own: any" options={[{ value: "yes", label: "In own collection" }, { value: "no", label: "Not in own collection" }]} /></div>
        <Checkbox label="Group by place" checked={group} onChange={(e) => { setGroup(e.target.checked); setPage(1); }} />
        {dirty && <Button variant="ghost" size="sm" onClick={() => { setQ(""); setSet(""); setRarity(""); setSupertype(""); setCopies(""); setResv(""); setPlace(""); setInOwn(""); setPage(1); }}>Clear filters</Button>}
      </div>
      {picked.size > 0 && <div className="flex flex-wrap items-center gap-3 rounded-lg bg-surface-2 px-3 py-2 text-sm" role="status">
        <span>{picked.size} stack{picked.size === 1 ? "" : "s"} selected</span>
        {picked.size < total && allOnPage && <Button variant="ghost" size="sm" disabled={pickAll.isPending} onClick={() => pickAll.mutate()}>Select all {total} matching</Button>}
        {pickAll.error && <span role="alert" className="text-danger">{(pickAll.error as Error).message}</span>}
        <BulkMoveOwnership kind="deck" ids={[...picked]} onDone={() => setPicked(new Set())} />
        <BulkMoveToPlace source="deck" onDone={() => setPicked(new Set())}
          rows={[...picked].map((id) => ({ id, quantity: rowInfo.current.get(id)?.quantity ?? 1, name: rowInfo.current.get(id)?.name ?? id }))} />
        <Button variant="ghost" size="sm" onClick={() => setPicked(new Set())}>Clear selection</Button>
      </div>}
      <QueryError q={list} label="Deck cards" />
      {list.isLoading && <Skeleton className="h-64 w-full" />}
      {list.data && items.length === 0 && <EmptyState title="No deck cards">{dirty ? "No cards match these filters." : "Scan bulk with Add by scanning (Deck cards mode), or move a stack from the Collection."}</EmptyState>}
      {items.length > 0 && <Table>
        <THead><Th className="w-8"><Checkbox aria-label="Select all on this page" label="" checked={allOnPage} onChange={togglePage} /></Th><Th>Card</Th>{th("Set", "set")}{th("Copies", "qty", true)}{th("Place", "place")}{th("Unit", "unit", true)}{th("Value", "value", true)}<Th>Reserved</Th></THead>
        <tbody>{items.map((i, n) => (
          <Fragment key={i.id}>
          {group && (n === 0 || groupOf(items[n - 1]) !== groupOf(i)) && <Tr className="bg-surface-2"><Td colSpan={8} className="text-xs font-semibold">{groupOf(i)}</Td></Tr>}
          <Tr className="cursor-pointer hover:bg-surface-2" onClick={() => setSel(i)}>
            <Td><span onClick={(e) => e.stopPropagation()}><input type="checkbox" className="h-4 w-4" aria-label={`Select ${i.card?.name ?? i.card_id}`} checked={picked.has(i.id)}
              onChange={() => setPicked((p) => { const n = new Set(p); n.has(i.id) ? n.delete(i.id) : n.add(i.id); return n; })} /></span></Td>
            <Td><div className="flex items-center gap-2">{i.card?.images?.small && <img src={i.card.images.small} alt="" className="h-10 rounded" />}
              <div><div className="font-medium">{i.card?.name ?? i.card_id} {i.ownership === "own" && <Badge tone="accent">Own</Badge>}</div><div className="text-xs text-muted">{i.card?.rarity}{i.variant ? ` · ${i.variant}` : ""} · {String(i.language).toUpperCase()}</div></div></div></Td>
            <Td className="text-muted">{i.card?.set?.name} · #{i.card?.number}</Td>
            <Td num>{i.quantity}</Td>
            <Td><PlaceChips i={i} /><div><OwnedBadge i={i} /></div></Td>
            <Td num>{i.value == null ? <span className="text-muted">no price</span> : money(Math.round(i.value / i.quantity))}</Td>
            <Td num>{i.value == null ? "—" : money(i.value)}</Td>
            <Td>{(i.reserved ?? 0) === 0 ? <Badge>free</Badge> : <div className="text-xs"><Badge>{`free ${i.free ?? 0} / reserved ${i.reserved}`}</Badge>
              <div className="mt-0.5 text-muted">{(i.decks ?? []).map((d: any, n: number) => <span key={d.id}>{n > 0 && ", "}<Link className="text-accent" to={`/decks/${d.id}`} onClick={(e) => e.stopPropagation()}>{d.name}</Link> ({d.quantity})</span>)}</div></div>}</Td>
          </Tr>
          </Fragment>))}</tbody>
      </Table>}
      {list.data && list.data.total > 0 && <Pagination page={page} pageSize={size} total={list.data.total} onPage={setPage} onPageSize={(n) => { setSize(n); setPage(1); }} />}
      <AddFromSet open={setOpen} onClose={() => setSetOpen(false)} onAdded={(copies, cards) => setAdded(`Added ${copies} cop${copies === 1 ? "y" : "ies"} of ${cards} card${cards === 1 ? "" : "s"} to Deck cards.`)} />
      <Drawer open={phoneOpen} onClose={() => setPhoneOpen(false)} title="Add deck cards by scanning"><div className="space-y-5"><ScanSession /><PhoneLink /></div></Drawer>
      <Drawer open={!!sel} onClose={() => setSel(null)} title={sel?.card?.name ?? "Deck card"}>{sel && <Details i={sel} onDone={done} />}</Drawer>
    </div>);
}

function Details({ i, onDone }: { i: any; onDone: () => void }) {
  const [qty, setQty] = useState(i.quantity);
  const [move, setMove] = useState(1);
  const [cond, setCond] = useState("NM");
  const save = useMutation({ mutationFn: () => api.deckCardPatch(i.id, { quantity: qty }), onSuccess: onDone });
  const del = useMutation({ mutationFn: () => api.deckCardRemove(i.id), onSuccess: onDone });
  const back = useMutation({ mutationFn: () => api.deckCardToCollection(i.id, move, cond), onSuccess: onDone });
  const err = (save.error ?? del.error ?? back.error) as Error | null;
  return (
    <div className="space-y-4 text-sm">
      <div className="flex gap-3">{i.card?.images?.small && <img src={i.card.images.small} alt="" className="w-28 rounded" />}
        <div className="space-y-1"><div className="text-muted">{i.card?.set?.name} · #{i.card?.number}</div>
          <div className="num">{i.value == null ? "No price" : <>Value <b>{money(i.value)}</b> for {i.quantity}</>}</div>
          <Link to={`/cards/${encodeURIComponent(i.card_id)}`}><Button variant="secondary" size="sm">Open card</Button></Link></div></div>
      <div className="flex items-center gap-3"><span className="text-muted">Copies</span><Stepper label="deck copies" value={qty} min={1} max={999} onChange={setQty} />
        <Button size="sm" disabled={qty === i.quantity || save.isPending} onClick={() => save.mutate()}>Save</Button></div>
      <section className="space-y-1 rounded border border-line p-3" aria-label="Places"><h3 className="font-medium">Where</h3><PlaceChips i={i} max={6} /><div><OwnedBadge i={i} /></div></section>
      <MoveOwnership kind="deck" id={i.id} quantity={i.quantity} ownership={i.ownership ?? "selling"} name={i.card?.name ?? "card"} onDone={onDone} />
      <form className="space-y-2 rounded border border-line p-3" aria-label="Move to Singles" onSubmit={(e) => { e.preventDefault(); back.mutate(); }}>
        <div className="font-medium">Move to Singles</div>
        <p className="text-xs text-muted">The copies become a raw stack in Singles (no cost, own) and count toward the collection value.</p>
        <div className="flex flex-wrap items-center gap-3"><Stepper label="copies to move" value={move} min={1} max={i.quantity} onChange={setMove} />
          <div className="w-24"><Select aria-label="Condition" value={cond} onChange={setCond} options={CONDITIONS.map((c) => ({ value: c, label: c }))} /></div>
          <Button type="submit" size="sm" variant="secondary" disabled={back.isPending}>Move</Button></div>
      </form>
      <Button size="sm" variant="secondary" disabled={del.isPending} onClick={() => { if (window.confirm(`Remove ${i.quantity} deck card(s)?`)) del.mutate(); }}>Remove from Deck cards</Button>
      {err && <p role="alert" className="text-danger">{err.message}</p>}
    </div>);
}
