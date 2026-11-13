import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, money, type DeckLevel, type DeckPower, type DeckProposal, type ProposalsOut } from "../../lib/api";
import { Badge, Button, Field, Input, Select } from "../ui";

const LEVELS: DeckLevel[] = ["beginner", "intermediate", "advanced"];
const POWERS: DeckPower[] = ["casual", "mid", "strong"];
const pct = (p: number) => `${Math.round(p * 100)}%`;

/** Candidate decks from the free Deck cards (8d). Read only until Accept; candidates share the pool, clashes are listed. */
export default function ProposeDecks({ onAccepted }: { onAccepted: (id: string) => void }) {
  const qc = useQueryClient();
  const [theme, setTheme] = useState("");
  const [level, setLevel] = useState<DeckLevel>("beginner");
  const [power, setPower] = useState<DeckPower>("casual");
  const [count, setCount] = useState("3");
  const [open, setOpen] = useState<number | null>(null);
  const run = useMutation({ mutationFn: () => api.deckPropose({ theme: theme.trim() || undefined, level, power, count: Number(count) }) });
  const accept = useMutation({ mutationFn: (p: DeckProposal) => api.deckProposalAccept(p),
    onSuccess: (d) => { qc.invalidateQueries({ queryKey: ["decks"] }); qc.invalidateQueries({ queryKey: ["deck-cards"] }); onAccepted(d.id); } });
  const out: ProposalsOut | undefined = run.data;
  return (
    <section aria-label="Propose decks" className="space-y-3 rounded border border-line p-3">
      <p className="text-sm text-muted">Builds candidates from your <b>free</b> Deck cards. Nothing is created or reserved until you accept one.</p>
      <form className="grid items-end gap-3 sm:grid-cols-5" onSubmit={(e) => { e.preventDefault(); setOpen(null); run.mutate(); }}>
        <Field label="Theme (type, Pokémon or keyword)"><Input aria-label="Theme" placeholder="e.g. Fire, Charizard, VMAX" value={theme} onChange={(e) => setTheme(e.target.value)} /></Field>
        <Field label="Level"><Select aria-label="Proposal level" value={level} onChange={(v) => setLevel(v as DeckLevel)} options={LEVELS.map((v) => ({ value: v, label: v }))} /></Field>
        <Field label="Power"><Select aria-label="Proposal power" value={power} onChange={(v) => setPower(v as DeckPower)} options={POWERS.map((v) => ({ value: v, label: v }))} /></Field>
        <Field label="Candidates"><Select aria-label="Candidates" value={count} onChange={setCount} options={["1", "2", "3", "4"].map((v) => ({ value: v, label: v }))} /></Field>
        <Button type="submit" disabled={run.isPending}>{run.isPending ? "Proposing…" : "Propose"}</Button>
      </form>
      {(run.error || accept.error) && <p role="alert" className="text-sm text-danger">{((run.error ?? accept.error) as Error).message}</p>}
      {out?.notes.map((n) => <p key={n} className="text-xs text-muted">{n}</p>)}
      {out && out.candidates.length === 0 && <p className="text-sm">No candidates.</p>}
      {out && out.clashes.length > 0 && (
        <div role="status" className="rounded border border-warn/40 bg-warn/10 p-2 text-sm">
          <b>Shared copies:</b> accepting one candidate leaves fewer for the others.
          <ul className="mt-1 list-disc pl-5">{out.clashes.map((c) => (
            <li key={c.stack_id}>{c.name}: {c.free} free, wanted by {Object.entries(c.wanted).map(([i, n]) => `#${Number(i) + 1} (${n})`).join(", ")}</li>))}</ul>
        </div>)}
      <div className="grid gap-3 lg:grid-cols-2">{out?.candidates.map((p, i) => (
        <article key={i} aria-label={`Candidate ${i + 1}`} className="space-y-2 rounded border border-line p-3">
          <div className="flex items-start justify-between gap-2">
            <div><div className="font-medium">#{i + 1} {p.name}</div><div className="text-xs text-muted">{p.level} · {p.power}</div></div>
            <Badge tone={p.ready ? "ok" : "warn"}>{p.ready ? "Ready" : "Not ready"}</Badge>
          </div>
          <p className="text-sm">{p.verdict}</p>
          <div className="flex flex-wrap gap-1.5 text-xs">
            {Object.entries(p.energy).map(([t, n]) => <Badge key={t}>{n} {t}</Badge>)}
            {p.playtest && <Badge tone="accent">Basic opening {pct(p.playtest.p_basic_opening)}</Badge>}
            {p.playtest && <Badge tone="accent">Energy t2 {pct(p.playtest.p_energy_turn2)}</Badge>}
            <Badge>{p.estimate.value == null ? "no price" : money(p.estimate.value)}</Badge>
          </div>
          {p.weak.length > 0 && <p className="text-xs text-muted">Weak: {p.weak.map((w) => `${w.name} (${w.why})`).join(", ")}</p>}
          <button type="button" className="text-xs text-accent" onClick={() => setOpen(open === i ? null : i)}>{open === i ? "Hide cards" : `Show cards (${p.cards.length})`}</button>
          {open === i && <ul className="max-h-48 overflow-auto text-xs">{p.cards.map((c) => <li key={c.stack_id}>{c.quantity} × {c.name} <span className="text-muted">{c.set} #{c.number}</span></li>)}</ul>}
          <Button size="sm" disabled={accept.isPending} onClick={() => accept.mutate(p)}>Accept this deck</Button>
        </article>))}</div>
    </section>);
}
