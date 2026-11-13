import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, money, type DeckFull, type DeckMsg, type DeckReport as Report } from "../../lib/api";
import { Badge, Button, Skeleton } from "../ui";

const pct = (p: number) => `${Math.round(p * 100)}%`;

function List({ title, items, tone }: { title: string; items: DeckMsg[]; tone: string }) {
  if (!items.length) return null;
  return <div><div className={`text-xs font-medium ${tone}`}>{title} ({items.length})</div>
    <ul className="mt-1 list-disc space-y-0.5 pl-5">{items.map((m, n) => <li key={n}>{m.text}</li>)}</ul></div>;
}

/** Live cohesion report of one deck (offline rules, docs/pokemon-deck-rules.md). */
export default function DeckReport({ deck, report, loading }: { deck: DeckFull; report?: Report; loading: boolean }) {
  const qc = useQueryClient();
  const apply = useMutation({ mutationFn: (b: { level?: Report["suggested_level"]; power?: Report["suggested_power"] }) => api.deckPatch(deck.id, b),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["decks"] }) });
  const price = useMutation({ mutationFn: () => api.deckPrices(deck.id),
    onSuccess: () => { for (const ms of [4000, 12000, 30000]) setTimeout(() => qc.invalidateQueries({ queryKey: ["decks"] }), ms); } });
  if (loading || !report) return <Skeleton className="h-40 w-full" />;
  const c = report.counts;
  return (
    <div className="space-y-3 text-sm" aria-label="Deck report">
      <div className="flex flex-wrap items-center gap-2"><Badge>{report.ready ? "Ready" : "Not ready"}</Badge><span>{report.verdict}</span></div>
      <div className="num text-muted">{c.total} / 60 · Pokémon {c.pokemon} · Trainer {c.trainer} · Energy {c.energy} ({c.basic_energy} basic, virtual)</div>
      {report.playtest && <div className="num text-muted" aria-label="Opening odds">Odds ({report.playtest.n} sims): Basic in opening hand {pct(report.playtest.p_basic_opening)} · energy by turn 2 {pct(report.playtest.p_energy_turn2)}</div>}
      <div className="flex flex-wrap items-center gap-3">
        <span>Value {report.estimate.value == null ? <span className="text-muted">no price</span> : <b>{money(report.estimate.value)}</b>}
          {report.estimate.unpriced > 0 && <span className="text-muted"> · {report.estimate.unpriced} card{report.estimate.unpriced === 1 ? "" : "s"} unpriced</span>}</span>
        {report.estimate.unpriced > 0 && <Button size="sm" variant="secondary" disabled={price.isPending} onClick={() => price.mutate()}>Calculate prices</Button>}
      </div>
      {(report.suggested_level !== deck.level || report.suggested_power !== deck.power) && <div className="flex flex-wrap items-center gap-2 rounded border border-line p-2 text-xs">
        <span className="text-muted">Suggested:</span>
        {report.suggested_level !== deck.level && <Button size="sm" variant="ghost" onClick={() => apply.mutate({ level: report.suggested_level })}>level {report.suggested_level}</Button>}
        {report.suggested_power !== deck.power && <Button size="sm" variant="ghost" onClick={() => apply.mutate({ power: report.suggested_power })}>power {report.suggested_power}</Button>}</div>}
      <List title="Errors" items={report.errors} tone="text-danger" />
      <List title="Warnings" items={report.warnings} tone="text-accent" />
      <List title="Info" items={report.info} tone="text-muted" />
      {report.suggestions.length > 0 && <div><div className="text-xs font-medium">Free cards that would help</div>
        <ul className="mt-1 list-disc space-y-0.5 pl-5">{report.suggestions.map((s) => <li key={s.card_id}>{s.name} ({s.free} free): {s.why}</li>)}</ul></div>}
    </div>);
}
