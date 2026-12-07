import { useEffect, useMemo, useRef, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type DeckBulkItem } from "../../lib/api";
import { QueryError } from "../QueryState";
import { OwnershipPick } from "../OwnershipControl";
import PlacePicker from "../PlacePicker";
import { usePlacePick } from "../../lib/place";
import { useOwnership } from "../../lib/ownership";
import { Badge, Button, Input, Modal, Select, Skeleton, Stepper } from "../ui";

const CHUNK = 20;
const PREFERRED = ["normal", "holofoil", "reverseHolofoil"];
/** Default print: normal, else holofoil, else reverseHolofoil, else the first listed ("" = card without variants). */
export const defaultVariant = (variants: string[] = []) => PREFERRED.find((v) => variants.includes(v)) ?? variants[0] ?? "";

/** Thumbnail with fallbacks (the catalog CDN misses some small images, e.g. Arcanine sv10-28): small, large, pokemontcg.io, then a blank box. */
function CardImg({ card }: { card: any }) {
  const urls: string[] = [card.images?.small, card.images?.large,
    card.set?.id && card.number ? `https://images.pokemontcg.io/${card.set.id}/${card.number}.png` : null].filter(Boolean);
  const [n, setN] = useState(0);
  return n < urls.length ? <img src={urls[n]} alt="" className="w-full rounded" onError={() => setN(n + 1)} /> : <div aria-hidden className="aspect-[5/7] w-full rounded border border-line bg-surface-2" />;
}
type Pick = { copies: number; variant: string };

/** Add from set: pick a set, tick cards (number order, loaded 20 at a time), set copies, add all in one request.
 *  Nothing is written before the confirm button. */
export default function AddFromSet({ open, onClose, onAdded }: { open: boolean; onClose: () => void; onAdded: (copies: number, cards: number) => void }) {
  const qc = useQueryClient();
  const [find, setFind] = useState("");
  const [setId, setSetId] = useState<string | null>(null);
  const [picks, setPicks] = useState<Record<string, Pick>>({});
  const [all, setAll] = useState(1);
  const [ownership, setOwnership] = useOwnership();
  const [place, setPlace] = usePlacePick();
  const sets = useQuery({ queryKey: ["sets", "all"], queryFn: () => api.sets(), enabled: open, staleTime: 60_000 });
  const cards = useInfiniteQuery({
    queryKey: ["deck-add-set", setId], enabled: open && !!setId, initialPageParam: 1,
    queryFn: ({ pageParam }) => api.cards({ set: setId, sort: "number", page: pageParam, page_size: CHUNK }),
    getNextPageParam: (last: any, pages) => (pages.length * CHUNK < last.total ? pages.length + 1 : undefined) });
  const counts = useQuery({ queryKey: ["deck-set-counts", setId], queryFn: () => api.deckCardsSetCounts(setId!), enabled: open && !!setId });
  const rows: any[] = useMemo(() => (cards.data?.pages ?? []).flatMap((p: any) => p.items), [cards.data]);
  const byId = useRef<Record<string, any>>({});
  rows.forEach((c) => { byId.current[c.id] = c; });
  const sentinel = useRef<HTMLDivElement | null>(null);
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = cards;
  useEffect(() => {
    const el = sentinel.current;
    if (!el || !hasNextPage || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((e) => { if (e[0].isIntersecting && !isFetchingNextPage) fetchNextPage(); });
    io.observe(el);
    return () => io.disconnect();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage, rows.length]);

  const shown = useMemo(() => {
    const t = find.trim().toLowerCase();
    return (sets.data ?? []).filter((s: any) => !t || `${s.name} ${s.external_id}`.toLowerCase().includes(t)).slice(0, 40);
  }, [sets.data, find]);
  const chosen = Object.entries(picks);
  const nCards = chosen.length;
  const nCopies = chosen.reduce((n, [, p]) => n + p.copies, 0);
  const defVariant = (c: any) => defaultVariant(c.variants);
  const toggle = (c: any) => setPicks((p) => { const n = { ...p }; if (n[c.id]) delete n[c.id]; else n[c.id] = { copies: all, variant: defVariant(c) }; return n; });
  const patch = (id: string, v: Partial<Pick>) => setPicks((p) => (p[id] ? { ...p, [id]: { ...p[id], ...v } } : p));
  const pickSet = (id: string) => { setSetId(id); setPicks({}); };
  const reset = () => { setSetId(null); setPicks({}); setFind(""); setAll(1); };
  const add = useMutation({
    mutationFn: () => api.deckCardsBulkAdd(chosen.map(([id, p]): DeckBulkItem => ({ card_id: id, variant: p.variant || null, language: byId.current[id]?.language ?? "en", quantity: p.copies, ownership, place_id: place || null }))),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["deck-cards"] }); qc.invalidateQueries({ queryKey: ["deck-set-counts"] }); onAdded(r.added_copies, r.added_cards); reset(); onClose(); } });
  const setName = (sets.data ?? []).find((s: any) => s.external_id === setId)?.name;
  const footer = setId ? (<div className="space-y-2">
    {add.error && <p role="alert" className="text-danger">{(add.error as Error).message}</p>}
    <div className="flex flex-wrap items-end gap-4"><OwnershipPick value={ownership} onChange={setOwnership} /><div className="min-w-56 flex-1"><PlacePicker value={place} onChange={setPlace} /></div>
      <span role="status" className="num ml-auto">{nCards} card{nCards === 1 ? "" : "s"}, {nCopies} cop{nCopies === 1 ? "y" : "ies"}</span>
      <Button disabled={nCards === 0 || add.isPending} onClick={() => add.mutate()}>Add to Deck cards</Button></div></div>) : undefined;
  return (
    <Modal open={open} onClose={onClose} title="Add deck cards from a set" footer={footer}>
      <div className="space-y-4 text-sm">
        {!setId ? <div className="mx-auto max-w-2xl space-y-2">
          <Input aria-label="Find set" placeholder="Search set name or code" value={find} onChange={(e) => setFind(e.target.value)} autoFocus />
          <QueryError q={sets} label="Sets" />
          {sets.isLoading && <Skeleton className="h-32 w-full" />}
          <ul className="divide-y divide-line rounded border border-line">{shown.map((s: any) => (
            <li key={s.external_id}><button type="button" className="flex w-full items-center justify-between px-3 py-2 text-left hover:bg-surface-2" onClick={() => pickSet(s.external_id)}>
              <span>{s.name}</span><span className="text-xs text-muted">{s.external_id} · {s.release_date ?? ""}</span></button></li>))}
            {sets.data && shown.length === 0 && <li className="px-3 py-2 text-muted">No set matches.</li>}</ul>
        </div> : <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div><span className="font-medium">{setName ?? setId}</span> <span className="text-muted">in number order</span></div>
            <Button variant="ghost" size="sm" onClick={reset}>Change set</Button></div>
          <div className="flex flex-wrap items-center gap-2 rounded border border-line p-2">
            <span className="text-muted">Copies for all ticked</span><Stepper label="copies for all" value={all} min={1} max={99} onChange={setAll} />
            <Button size="sm" variant="secondary" disabled={nCards === 0} onClick={() => setPicks((p) => Object.fromEntries(Object.entries(p).map(([k, v]) => [k, { ...v, copies: all }])))}>Apply to ticked</Button>
            <Button size="sm" variant="ghost" onClick={() => setPicks((p) => { const n = { ...p }; rows.forEach((c) => { if (!n[c.id]) n[c.id] = { copies: all, variant: defVariant(c) }; }); return n; })}>Tick all loaded</Button>
            <Button size="sm" variant="ghost" disabled={nCards === 0} onClick={() => setPicks({})}>Clear</Button></div>
          <QueryError q={cards} label="Cards" />
          {cards.isLoading && <Skeleton className="h-64 w-full" />}
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">{rows.map((c) => {
            const p = picks[c.id]; const inDeck = counts.data?.[c.id] ?? 0;
            return (<li key={c.id} data-testid={`row-${c.number}`} onClick={() => toggle(c)}
              className={`relative flex cursor-pointer select-none flex-col gap-2 rounded-lg border p-3 hover:bg-surface-2 ${p ? "border-accent bg-accent/10" : "border-line"}`}>
              <input type="checkbox" className="absolute left-2 top-2 z-10 h-5 w-5" aria-label={`Tick ${c.name} ${c.number}`} checked={!!p} onClick={(e) => e.stopPropagation()} onChange={() => toggle(c)} />
              {inDeck > 0 && <Badge className="absolute right-2 top-2 z-10">in deck cards: {inDeck}</Badge>}
              <div className="px-2 pt-4"><CardImg card={c} /></div>
              <div className="min-w-0"><div className="truncate font-medium">{c.name}</div>
                <div className="truncate text-xs text-muted">#{c.number} · {c.rarity}</div></div>
              {p && <div className="flex flex-wrap items-center gap-2" onClick={(e) => e.stopPropagation()}>
                {(c.variants ?? []).length > 1 && <div className="w-full"><Select aria-label={`Variant ${c.name} ${c.number}`} value={p.variant} onChange={(v) => patch(c.id, { variant: v })} options={c.variants.map((v: string) => ({ value: v, label: v }))} /></div>}
                <Stepper label={`copies ${c.name} ${c.number}`} value={p.copies} min={1} max={99} onChange={(v) => patch(c.id, { copies: v })} /></div>}
            </li>);
          })}</ul>
          <div ref={sentinel} className="h-6 text-center text-xs text-muted">{isFetchingNextPage ? "Loading…" : hasNextPage ? <button type="button" className="underline" onClick={() => fetchNextPage()}>Load more</button> : rows.length > 0 ? "End of set" : ""}</div>
        </>}
      </div>
    </Modal>);
}
