import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, type MtgPick } from "../../lib/api";
import { Badge, Button, Input } from "../ui";

function Row({ p, label, onPick }: { p: MtgPick; label: string; onPick: () => void }) {
  return (
    <li className="flex items-center gap-2 p-2 text-sm">
      {p.image && <img src={p.image} alt="" className="h-12 rounded" />}
      <div className="min-w-0 flex-1"><div className="truncate font-medium">{p.name}</div>
        <div className="truncate text-xs text-muted">{p.type} · {p.set} #{p.number}</div></div>
      <Badge title="Colour identity">{p.identity.join("") || "colourless"}</Badge>
      <Badge>{`free ${p.free}`}</Badge>
      {p.source === "collection" && <Badge tone="warn" title="A Single from your collection">Single</Badge>}
      <Button size="sm" variant="secondary" aria-label={`${label} ${p.name}`} onClick={onPick}>{label}</Button>
    </li>);
}

/** Eligible owned commanders (searchable); after one is picked, only the cards that legally pair with it are offered as a partner. */
export default function CommanderPicker({ onChange, singles = false }: { onChange: (stackIds: string[]) => void; singles?: boolean }) {
  const [q, setQ] = useState("");
  const [first, setFirst] = useState<MtgPick | null>(null);
  const [second, setSecond] = useState<MtgPick | null>(null);
  const list = useQuery({ queryKey: ["mtg-decks", "commanders", q, singles], placeholderData: keepPreviousData, queryFn: () => api.mtgCommanders(q.trim() || undefined, singles), enabled: !first });
  const pair = useQuery({ queryKey: ["mtg-decks", "partners", first?.stack_id, q, singles], placeholderData: keepPreviousData, queryFn: () => api.mtgPartners(first!.stack_id, q.trim() || undefined, singles), enabled: !!first && !second });
  const set = (a: MtgPick | null, b: MtgPick | null) => { setFirst(a); setSecond(b); setQ(""); onChange([a, b].filter(Boolean).map((x) => x!.stack_id)); };
  if (first) return (
    <div className="space-y-2" aria-label="Commander picker">
      <div className="flex flex-wrap items-center gap-2 text-sm"><b>Commander:</b> {first.name}{second && <> + <b>{second.name}</b></>}
        <Button size="sm" variant="ghost" onClick={() => set(null, null)}>Change</Button></div>
      {!second && <>
        <div className="text-xs text-muted">Partner (optional): only cards that legally pair with {first.name}.</div>
        <Input aria-label="Search partners" placeholder="Search partners" value={q} onChange={(e) => setQ(e.target.value)} />
        {pair.data && pair.data.length === 0 && <p className="text-sm text-muted">No owned card pairs with this commander.</p>}
        <ul className="max-h-64 divide-y divide-line overflow-auto rounded border border-line">{(pair.data ?? []).map((p) => <Row key={p.stack_id} p={p} label="Pair with" onPick={() => set(first, p)} />)}</ul></>}
    </div>);
  return (
    <div className="space-y-2" aria-label="Commander picker">
      <Input aria-label="Search commanders" placeholder="Search your commanders" value={q} onChange={(e) => setQ(e.target.value)} />
      {list.data && list.data.length === 0 && <p className="text-sm text-muted">No eligible commander in your free Deck cards (or Singles, when ticked) (a Legendary Creature, or a Planeswalker that can lead a deck).</p>}
      <ul className="max-h-72 divide-y divide-line overflow-auto rounded border border-line">{(list.data ?? []).map((p) => <Row key={p.stack_id} p={p} label="Pick" onPick={() => set(p, null)} />)}</ul>
    </div>);
}
