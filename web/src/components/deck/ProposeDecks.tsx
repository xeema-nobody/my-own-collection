import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, money, type DeckLevel, type DeckPower, type DeckProposal, type PlaytestStats, type ProposalHint, type ProposalsOut } from "../../lib/api";
import DeckCardsView from "./DeckCardsView";
import Playtest from "./Playtest";
import { Badge, Button, Checkbox, Field, Input, Select } from "../ui";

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
  const [special, setSpecial] = useState(true);
  const [open, setOpen] = useState<number | null>(null);
  const [all, setAll] = useState<number | null>(null);
  const run = useMutation({ mutationFn: (seed?: number) => api.deckPropose({ theme: theme.trim() || undefined, level, power, count: Number(count), seed, special_energy: special }) });
  const accept = useMutation({ mutationFn: (p: DeckProposal) => api.deckProposalAccept(p),
    onSuccess: (d) => { qc.invalidateQueries({ queryKey: ["decks"] }); qc.invalidateQueries({ queryKey: ["deck-cards"] }); onAccepted(d.id); } });
  const [tryIdx, setTryIdx] = useState<number | null>(null);
  const [cmp, setCmp] = useState<Record<number, PlaytestStats>>({});
  const compare = useMutation({ mutationFn: async (cs: DeckProposal[]) => {
    const r: Record<number, PlaytestStats> = {};
    for (let i = 0; i < cs.length; i++) r[i] = await api.candPlaytestStats(cs[i], 5000);
    return r; }, onSuccess: setCmp });
  const [wished, setWished] = useState<Record<string, boolean>>({});
  const wish = useMutation({ mutationFn: (h: ProposalHint) => api.addWish({ card_id: h.card_id! }),
    onSuccess: (_, h) => { setWished((w) => ({ ...w, [h.needs]: true })); qc.invalidateQueries({ queryKey: ["wishlist"] }); } });
  const reset = () => { setOpen(null); setAll(null); setTryIdx(null); setCmp({}); };
  const out: ProposalsOut | undefined = run.data;
  return (
    <section aria-label="Propose decks" className="space-y-3 rounded border border-line p-3">
      <p className="text-sm text-muted">Builds candidates from your <b>free</b> Deck cards. Nothing is created or reserved until you accept one.</p>
      <form className="grid items-end gap-3 sm:grid-cols-6" onSubmit={(e) => { e.preventDefault(); reset(); run.mutate(undefined); }}>
        <Field label="Theme (type, Pokémon or keyword)"><Input aria-label="Theme" placeholder="e.g. Fire, Charizard, VMAX" value={theme} onChange={(e) => setTheme(e.target.value)} /></Field>
        <Field label="Level"><Select aria-label="Proposal level" value={level} onChange={(v) => setLevel(v as DeckLevel)} options={LEVELS.map((v) => ({ value: v, label: v }))} /></Field>
        <Field label="Power"><Select aria-label="Proposal power" value={power} onChange={(v) => setPower(v as DeckPower)} options={POWERS.map((v) => ({ value: v, label: v }))} /></Field>
        <Field label="Candidates"><Select aria-label="Candidates" value={count} onChange={setCount} options={["1", "2", "3", "4"].map((v) => ({ value: v, label: v }))} /></Field>
        <Checkbox label="Use Special Energy" checked={special} onChange={(e) => setSpecial(e.target.checked)} />
        <Button type="submit" disabled={run.isPending}>{run.isPending ? "Proposing…" : "Propose"}</Button>
      </form>
      {out && <Button size="sm" variant="secondary" disabled={run.isPending} onClick={() => { reset(); run.mutate(1 + Math.floor(Math.random() * 2 ** 30)); }}>Regenerate</Button>}
      {(run.error || accept.error) && <p role="alert" className="text-sm text-danger">{((run.error ?? accept.error) as Error).message}</p>}
      {out?.notes.map((n) => <p key={n} className="text-xs text-muted">{n}</p>)}
      {out && out.candidates.length === 0 && <p className="text-sm">No candidates.</p>}
      {out && !!out.hints?.length && (
        <div aria-label="One card away" className="rounded border border-line p-2 text-sm">
          <b>One card away</b> <span className="text-xs text-muted">(an evolution without its pre-evolution, or a Trainer the deck would use)</span>
          <ul className="mt-1 space-y-1">{out.hints.map((h) => (
            <li key={h.name} className="flex flex-wrap items-center gap-2 text-xs">
              {h.kind === "trainer" ? <span>No <b>{h.name}</b> in your pool ({h.role} slot empty)</span> : <span>{h.name} ({h.copies}) needs <b>{h.needs}</b></span>}
              {h.card_id && <Button size="sm" variant="secondary" disabled={wished[h.needs] || wish.isPending} onClick={() => wish.mutate(h)}>{wished[h.needs] ? "On wishlist" : `Add ${h.needs} to wishlist`}</Button>}
            </li>))}</ul>
          {wish.error && <p role="alert" className="text-sm text-danger">{(wish.error as Error).message}</p>}
        </div>)}
      {out && out.clashes.length > 0 && (
        <div role="status" className="rounded border border-warn/40 bg-warn/10 p-2 text-sm">
          <b>Shared copies:</b> accepting one candidate leaves fewer for the others.
          <ul className="mt-1 list-disc pl-5">{out.clashes.map((c) => (
            <li key={c.stack_id}>{c.name}: {c.free} free, wanted by {Object.entries(c.wanted).map(([i, n]) => `#${Number(i) + 1} (${n})`).join(", ")}</li>))}</ul>
        </div>)}
      {out && out.candidates.length > 1 && (
        <div className="space-y-1">
          <Button size="sm" variant="secondary" disabled={compare.isPending} onClick={() => compare.mutate(out.candidates)}>{compare.isPending ? "Simulating…" : "Compare opening odds (5000 sims each)"}</Button>
          {Object.keys(cmp).length > 0 && (
            <table aria-label="Odds comparison" className="num w-full text-xs">
              <thead><tr className="text-left text-muted"><th>Candidate</th><th>Basic opening</th><th>Energy t2</th><th>Basic + energy</th><th>Mulligans</th></tr></thead>
              <tbody>{out.candidates.map((c, i) => cmp[i] && (
                <tr key={i}><td>#{i + 1} {c.name}</td><td>{pct(cmp[i].p_basic_opening)}</td><td>{pct(cmp[i].p_energy_turn2)}</td>
                  <td>{pct(cmp[i].p_basic_and_energy_opening)}</td><td>{cmp[i].mean_mulligans.toFixed(2)}</td></tr>))}</tbody>
            </table>)}
          {compare.error && <p role="alert" className="text-sm text-danger">{(compare.error as Error).message}</p>}
        </div>)}
      <div className="grid gap-3 lg:grid-cols-2">{out?.candidates.map((p, i) => (
        <article key={i} aria-label={`Candidate ${i + 1}`} className="space-y-2 rounded border border-line p-3">
          <div className="flex items-start justify-between gap-2">
            <div><div className="font-medium">#{i + 1} {p.name}</div><div className="text-xs text-muted">{p.level} · {p.power}</div></div>
            <Badge tone={p.ready ? "ok" : "warn"}>{p.ready ? "Ready" : "Not ready"}</Badge>
          </div>
          {p.why && p.why.length > 0 && (
            <ul aria-label={`Why candidate ${i + 1}`} className="list-disc space-y-0.5 pl-5 text-xs">
              {p.why.map((w, k) => <li key={k} className={k === 0 ? "font-medium list-none -ml-5" : ""}>{w}</li>)}</ul>)}
          <p className="text-sm">{p.verdict}</p>
          {!!p.left_out?.length && (
            <details aria-label={`Not used and why ${i + 1}`} className="rounded border border-line p-2 text-xs">
              <summary className="cursor-pointer text-muted">Not used and why ({p.left_out.length})</summary>
              <ul className="mt-1 max-h-40 space-y-0.5 overflow-auto">{p.left_out.map((l) => <li key={l.name}><b>{l.name}</b>: <span className="text-muted">{l.reason}</span></li>)}</ul>
            </details>)}
          <div className="rounded border border-line p-2 text-xs" aria-label={`Basic energy to add ${i + 1}`}>
            <b>Basic energy to add: {Object.values(p.energy).reduce((a, n) => a + n, 0)}</b> <span className="text-muted">(virtual, not taken from Deck cards)</span>
            <div className="mt-1 flex flex-wrap gap-1.5">{Object.entries(p.energy).map(([t, n]) => <Badge key={t}>{n} {t}</Badge>)}</div>
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs">
            {p.playtest && <Badge tone="accent">Basic opening {pct(p.playtest.p_basic_opening)}</Badge>}
            {p.playtest && <Badge tone="accent">Energy t2 {pct(p.playtest.p_energy_turn2)}</Badge>}
            <Badge>{p.estimate.value == null ? "no price" : money(p.estimate.value)}</Badge>
          </div>
          {p.weak.length > 0 && <p className="text-xs text-muted">Weak: {p.weak.map((w) => `${w.name} (${w.why})`).join(", ")}</p>}
          <button type="button" className="text-xs text-accent" onClick={() => setOpen(open === i ? null : i)}>{open === i ? "Hide cards" : `Show cards (${p.cards.length})`}</button>
          <button type="button" className="ml-3 text-xs text-accent" onClick={() => setAll(all === i ? null : i)}>{all === i ? "Hide all cards" : "See all cards"}</button>
          {all === i && <DeckCardsView p={p} index={i} energyImages={out?.energy_images} />}
          {open === i && <ul className="max-h-48 overflow-auto text-xs">{p.cards.map((c) => <li key={c.stack_id}>{c.quantity} × {c.name} <span className="text-muted">{c.set} #{c.number}</span></li>)}</ul>}
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="secondary" disabled={!p.ready} onClick={() => setTryIdx(tryIdx === i ? null : i)}>{tryIdx === i ? "Close trial" : "Try this deck"}</Button>
            <Button size="sm" disabled={accept.isPending} onClick={() => accept.mutate(p)}>Accept this deck</Button>
          </div>
          <p className="text-xs text-muted">Accepting keeps the cards in Deck cards, reserved for this deck. Dissolve deck frees them.</p>
          {tryIdx === i && <Playtest key={`try-${i}`} source={{ start: () => api.candPlaytestStart(p), act: (st, a, sl) => api.candPlaytestAct(p, st, a, sl), stats: (n) => api.candPlaytestStats(p, n) }} />}
        </article>))}</div>
    </section>);
}
