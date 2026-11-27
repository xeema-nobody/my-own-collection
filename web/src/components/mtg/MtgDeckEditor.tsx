import { useEffect, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, type DeckPower, type MtgCard, type MtgDeck } from "../../lib/api";
import { Badge, Button, Checkbox, Field, Input, Select, Skeleton, Stepper } from "../ui";
import MtgReport from "./MtgReport";

const POWERS: DeckPower[] = ["casual", "mid", "strong"];
const BASICS = ["Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"];
const GROUPS = ["Commander", "Ramp", "Draw", "Removal", "Sweepers", "Tutors", "Creatures", "Other spells", "Lands"] as const;
const ROLE_FILTERS = [["", "All"], ["ramp", "Ramp"], ["draw", "Draw"], ["removal", "Removal"], ["sweeper", "Sweepers"], ["tutor", "Tutors"], ["land", "Lands"]] as const;

function groupOf(c: MtgCard): (typeof GROUPS)[number] {
  if (c.commander) return "Commander";
  if (c.land === 1) return "Lands";
  switch (c.role) {
    case "ramp": return "Ramp"; case "draw": return "Draw"; case "removal": return "Removal"; case "sweeper": return "Sweepers"; case "tutor": return "Tutors";
  }
  return c.kind === "creature" ? "Creatures" : "Other spells";
}

function Pool({ id, busy, onAdd }: { id: string; busy: boolean; onAdd: (stackId: string) => void }) {
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [singles, setSingles] = useState(false);
  const pool = useQuery({ queryKey: ["mtg-decks", "pool", id, q, role, singles], placeholderData: keepPreviousData, queryFn: () => api.mtgDeckPool(id, { q: q.trim() || undefined, role: role || undefined, singles: singles || undefined }) });
  return (
    <section aria-label="Add cards" className="space-y-2">
      <div className="text-xs font-medium text-muted">Free cards in the colour identity{pool.data ? ` (${pool.data.total})` : ""}</div>
      <Input aria-label="Search free cards" placeholder="Search free cards" value={q} onChange={(e) => setQ(e.target.value)} />
      <Checkbox label="Include Singles" checked={singles} onChange={(e) => setSingles(e.target.checked)} />
      <Select aria-label="Role filter" value={role} onChange={setRole} options={ROLE_FILTERS.map(([value, label]) => ({ value, label }))} />
      {pool.data && pool.data.items.length === 0 && <p className="text-sm text-muted">No free card matches inside this identity.</p>}
      <ul className="max-h-96 divide-y divide-line overflow-auto rounded border border-line">{(pool.data?.items ?? []).map((i) => (
        <li key={i.stack_id} className="flex items-center gap-2 p-2 text-sm">
          {i.image && <img src={i.image} alt="" className="h-10 rounded" />}
          <div className="min-w-0 flex-1"><div className="truncate font-medium">{i.name}</div><div className="truncate text-xs text-muted">{i.type}{i.role ? ` · ${i.role}` : ""}</div></div>
          {i.source === "collection" && <Badge title="A Single from your collection">Single</Badge>}
          {i.in_deck && <Badge tone="warn" title="Singleton: one copy per name">in deck</Badge>}
          <Button size="sm" variant="secondary" disabled={busy || i.in_deck} aria-label={`Add ${i.name}`} onClick={() => onAdd(i.stack_id)}>Add</Button>
        </li>))}</ul>
    </section>);
}

/** Commander deck editor: cards grouped by role / type, free basics, live report, and a picker of free cards inside the identity. */
export default function MtgDeckEditor({ id, onDissolved }: { id: string; onDissolved: () => void }) {
  const qc = useQueryClient();
  const deck = useQuery({ queryKey: ["mtg-decks", "one", id], queryFn: () => api.mtgDeck(id) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["mtg-decks"] }); qc.invalidateQueries({ queryKey: ["deck-cards"] }); };
  const setCards = useMutation({ mutationFn: (b: Parameters<typeof api.mtgDeckSetCards>[1]) => api.mtgDeckSetCards(id, b), onSuccess: refresh });
  const patch = useMutation({ mutationFn: (b: Parameters<typeof api.mtgDeckPatch>[1]) => api.mtgDeckPatch(id, b), onSuccess: refresh });
  const dissolve = useMutation({ mutationFn: () => api.mtgDeckDissolve(id), onSuccess: () => { refresh(); onDissolved(); } });
  const d: MtgDeck | undefined = deck.data;
  const [name, setName] = useState("");
  useEffect(() => { if (d) setName(d.name); }, [d?.id, d?.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!d) return <Skeleton className="h-64 w-full" />;
  const owned = d.cards.filter((c) => c.stack_id);
  const body = (cards: { stack_id: string; quantity: number }[]) => ({ cards, commanders: d.commanders.map((c) => c.stack_id).filter((s) => cards.some((x) => x.stack_id === s)), basic_fill: d.basic_fill });
  const list = owned.map((c) => ({ stack_id: c.stack_id!, quantity: c.quantity }));
  const change = (stack: string, qty: number) => setCards.mutate(body(list.flatMap((e) => (e.stack_id !== stack ? [e] : qty > 0 ? [{ ...e, quantity: qty }] : []))));
  const add = (stack: string) => setCards.mutate(body([...list, { stack_id: stack, quantity: 1 }]));
  const err = (setCards.error ?? patch.error ?? dissolve.error) as Error | null;
  const rows = (g: (typeof GROUPS)[number]) => d.cards.filter((c) => groupOf(c) === g);
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3" aria-label="Commanders">
          {d.commanders.length === 0 && <span className="text-sm text-muted">No commander yet: add a Legendary Creature from the list on the right.</span>}
          {d.commanders.map((c) => <div key={c.stack_id} className="flex items-center gap-2">{c.image && <img src={c.image} alt="" className="h-16 rounded" />}<div><div className="text-xs text-muted">Commander</div><b>{c.name}</b></div></div>)}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} onBlur={() => name.trim() && name !== d.name && patch.mutate({ name: name.trim() })} /></Field>
          <Field label="Power"><Select aria-label="Power" value={d.power} onChange={(v) => patch.mutate({ power: v as DeckPower })} options={POWERS.map((v) => ({ value: v, label: v }))} /></Field>
        </div>
        <section aria-label="Free basic lands"><div className="mb-1 text-xs font-medium text-muted">Free basic lands (virtual, part of the 100)</div>
          <div className="flex flex-wrap gap-3">{BASICS.map((b) => (
            <div key={b} className="flex items-center gap-1.5 text-sm"><span className="w-16 text-muted">{b}</span>
              <Stepper label={`${b} basics`} value={d.basic_fill[b] ?? 0} min={0} max={99} disabled={patch.isPending} onChange={(v) => patch.mutate({ basic_fill: { ...d.basic_fill, [b]: v } })} /></div>))}</div></section>
        {GROUPS.map((g) => { const rs = rows(g); if (!rs.length) return null; return (
          <section key={g} aria-label={g}><div className="mb-1 text-xs font-medium text-muted">{g} ({rs.reduce((n, c) => n + c.quantity, 0)})</div>
            <ul className="divide-y divide-line rounded border border-line">{rs.map((e) => (
              <li key={e.stack_id ?? e.name} className="flex items-center gap-2 p-2 text-sm">
                {e.image && <img src={e.image} alt="" className="h-10 rounded" />}
                <div className="min-w-0 flex-1"><div className="truncate font-medium">{e.name}</div><div className="truncate text-xs text-muted">{e.type}{e.mana_cost ? ` · ${e.mana_cost}` : ""}</div></div>
                {e.source === "collection" && <Badge title="A Single from your collection">Single</Badge>}
                {!e.virtual && <span className="num text-xs text-muted">{e.value == null ? "no price" : money(e.value)}</span>}
                {e.virtual ? <span className="num text-xs text-muted">{e.quantity} free</span>
                  : e.commander ? <Badge>commander</Badge>
                  : <Stepper label={`${e.name} copies`} value={e.quantity} min={0} max={e.max ?? undefined} disabled={setCards.isPending} onChange={(v) => change(e.stack_id!, v)} />}
              </li>))}</ul></section>); })}
        {err && <p role="alert" className="text-sm text-danger">{err.message}</p>}
        <Button variant="secondary" size="sm" disabled={dissolve.isPending} onClick={() => { if (window.confirm(`Dissolve "${d.name}"? Its cards become free again.`)) dissolve.mutate(); }}>Dissolve deck</Button>
      </div>
      <div className="space-y-5">
        <MtgReport report={d.report} estimate={d.estimate} />
        <Pool id={d.id} busy={setCards.isPending} onAdd={add} />
      </div>
    </div>);
}
