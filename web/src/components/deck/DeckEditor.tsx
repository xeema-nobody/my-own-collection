import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ENERGY_TYPES, money, type DeckFull, type DeckLevel, type DeckPower } from "../../lib/api";
import { Button, Checkbox, Field, Input, Select, Skeleton, Stepper } from "../ui";
import DeckReport from "./DeckReport";
import FreeCardPicker from "./FreeCardPicker";
import Playtest from "./Playtest";

const LEVELS: DeckLevel[] = ["beginner", "intermediate", "advanced"];
const POWERS: DeckPower[] = ["casual", "mid", "strong"];

export default function DeckEditor({ id, onDissolved }: { id: string; onDissolved: () => void }) {
  const qc = useQueryClient();
  const deck = useQuery({ queryKey: ["decks", "one", id], queryFn: () => api.deck(id) });
  const report = useQuery({ queryKey: ["decks", "report", id], queryFn: () => api.deckReport(id) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["decks"] }); qc.invalidateQueries({ queryKey: ["deck-cards"] }); };
  const setCards = useMutation({ mutationFn: (cards: { stack_id: string; quantity: number }[]) => api.deckSetCards(id, cards), onSuccess: refresh });
  const patch = useMutation({ mutationFn: (b: Parameters<typeof api.deckPatch>[1]) => api.deckPatch(id, b), onSuccess: refresh });
  const dissolve = useMutation({ mutationFn: () => api.deckDissolve(id), onSuccess: () => { refresh(); onDissolved(); } });
  const d = deck.data;
  const [name, setName] = useState("");
  const [theme, setTheme] = useState("");
  const [notes, setNotes] = useState("");
  useEffect(() => { if (d) { setName(d.name); setTheme(d.theme ?? ""); setNotes(d.notes ?? ""); } }, [d?.id, d?.updated_at]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!d) return <Skeleton className="h-64 w-full" />;
  const list = (c: DeckFull["cards"]) => c.map((e) => ({ stack_id: e.stack_id, quantity: e.quantity }));
  const change = (stack: string, qty: number) => setCards.mutate(list(d.cards).flatMap((e) => (e.stack_id !== stack ? [e] : qty > 0 ? [{ ...e, quantity: qty }] : [])));
  const add = (stack: string) => {
    const have = d.cards.find((e) => e.stack_id === stack);
    if (have) change(stack, have.quantity + 1); else setCards.mutate([...list(d.cards), { stack_id: stack, quantity: 1 }]);
  };
  const err = (setCards.error ?? patch.error ?? dissolve.error) as Error | null;
  const taken = Object.fromEntries(d.cards.map((e) => [e.stack_id, e.quantity]));
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name"><Input value={name} onChange={(e) => setName(e.target.value)} onBlur={() => name.trim() && name !== d.name && patch.mutate({ name: name.trim() })} /></Field>
          <Field label="Theme"><Input value={theme} onChange={(e) => setTheme(e.target.value)} onBlur={() => theme !== (d.theme ?? "") && patch.mutate({ theme })} /></Field>
          <Field label="Level"><Select aria-label="Level" value={d.level} onChange={(v) => patch.mutate({ level: v as DeckLevel })} options={LEVELS.map((v) => ({ value: v, label: v }))} /></Field>
          <Field label="Power"><Select aria-label="Power" value={d.power} onChange={(v) => patch.mutate({ power: v as DeckPower })} options={POWERS.map((v) => ({ value: v, label: v }))} /></Field>
        </div>
        <Field label="Notes"><Input value={notes} onChange={(e) => setNotes(e.target.value)} onBlur={() => notes !== (d.notes ?? "") && patch.mutate({ notes })} /></Field>
        <Checkbox label="Allow missing cards (adds wishlist fill ideas)" checked={d.allow_missing} onChange={(e) => patch.mutate({ allow_missing: e.target.checked })} />
        <Checkbox label="Random-eligible (may be drawn for a mystery deck listing)" checked={d.random_eligible} onChange={(e) => patch.mutate({ random_eligible: e.target.checked })} />
        <section aria-label="Basic energy"><div className="mb-1 text-xs font-medium text-muted">Basic energy (virtual, part of the 60)</div>
          <div className="flex flex-wrap gap-3">{ENERGY_TYPES.map((t) => (
            <div key={t} className="flex items-center gap-1.5 text-sm"><span className="w-20 text-muted">{t}</span>
              <Stepper label={`${t} energy`} value={d.energy[t] ?? 0} min={0} max={60} onChange={(v) => patch.mutate({ energy: { ...d.energy, [t]: v } })} /></div>))}</div></section>
        <section aria-label="Deck cards"><div className="mb-1 text-xs font-medium text-muted">Cards in this deck ({d.cards.reduce((n, e) => n + e.quantity, 0)})</div>
          {d.cards.length === 0 ? <p className="text-sm text-muted">No cards yet: add free deck cards on the right.</p> :
            <ul className="divide-y divide-line rounded border border-line">{d.cards.map((e) => (
              <li key={e.stack_id} className="flex items-center gap-2 p-2 text-sm">
                {e.image && <img src={e.image} alt="" className="h-10 rounded" />}
                <div className="min-w-0 flex-1"><div className="truncate font-medium">{e.name}</div><div className="truncate text-xs text-muted">{e.set} · #{e.number} · {e.supertype}</div></div>
                <span className="num text-xs text-muted">{e.value == null ? "no price" : money(e.value)}</span>
                <Stepper label={`${e.name} copies`} value={e.quantity} min={0} max={e.max} disabled={setCards.isPending} onChange={(v) => change(e.stack_id, v)} />
              </li>))}</ul>}</section>
        {err && <p role="alert" className="text-sm text-danger">{err.message}</p>}
        <Button variant="secondary" size="sm" disabled={dissolve.isPending} onClick={() => { if (window.confirm(`Dissolve "${d.name}"? Its cards become free again.`)) dissolve.mutate(); }}>Dissolve deck</Button>
      </div>
      <div className="space-y-5">
        <DeckReport deck={d} report={report.data} loading={report.isLoading} />
        {report.data?.ready ? <Playtest deckId={d.id} /> : <p className="text-xs text-muted">Playtest unlocks at 60 cards with a Basic Pokémon.</p>}
        <FreeCardPicker taken={taken} busy={setCards.isPending} onAdd={add} />
      </div>
    </div>);
}
