import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, type PlaytestAction, type PlaytestCard, type PlaytestState, type PlaytestStats } from "../../lib/api";
import { Badge, Button } from "../ui";

const pct = (p: number) => `${(p * 100).toFixed(1)}%`;

function Face({ c, onClick, label }: { c: PlaytestCard; onClick?: () => void; label?: string }) {
  const body = c.image ? <img src={c.image} alt={c.name} className="h-28 rounded" /> :
    <span className="flex h-28 w-20 items-center justify-center rounded border border-line bg-surface p-1 text-center text-xs">{c.name}</span>;
  return onClick ? <button type="button" aria-label={label ?? c.name} title={label ?? c.name} onClick={onClick} className="shrink-0 hover:opacity-80">{body}</button> : <span className="shrink-0">{body}</span>;
}

export type PlaytestSource = {
  start: () => Promise<{ state: PlaytestState; cards: PlaytestCard[] }>;
  act: (state: PlaytestState, action: PlaytestAction, slot?: number) => Promise<{ state: PlaytestState }>;
  stats: (n: number) => Promise<PlaytestStats>;
};

/** Solo playtest of a ready deck: state lives here, the server only deals and validates (docs/pokemon-deck-rules.md section 5). */
export default function Playtest({ deckId, source }: { deckId?: string; source?: PlaytestSource }) {
  const src: PlaytestSource = source ?? {
    start: () => api.playtestStart(deckId!), act: (st, a, sl) => api.playtestAct(deckId!, st, a, sl), stats: (n) => api.playtestStats(deckId!, n) };
  const [cards, setCards] = useState<PlaytestCard[]>([]);
  const [state, setState] = useState<PlaytestState | null>(null);
  const start = useMutation({ mutationFn: () => src.start(), onSuccess: (r) => { setCards(r.cards); setState(r.state); } });
  const act = useMutation({ mutationFn: (a: { action: PlaytestAction; slot?: number }) => src.act(state!, a.action, a.slot), onSuccess: (r) => setState(r.state) });
  const odds = useMutation({ mutationFn: () => src.stats(5000) });
  const err = (start.error ?? act.error ?? odds.error) as Error | null;
  const z = state?.zones;
  return (
    <section aria-label="Playtest" className="space-y-3 rounded border border-line p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">Playtest</span>
        <Button size="sm" disabled={start.isPending} onClick={() => start.mutate()}>{state ? "Restart" : "Start"}</Button>
        {state && <>
          <Button size="sm" variant="secondary" disabled={act.isPending} onClick={() => act.mutate({ action: "next_turn" })}>Next turn</Button>
          <Button size="sm" variant="secondary" disabled={act.isPending} onClick={() => act.mutate({ action: "draw" })}>Draw</Button>
          <Button size="sm" variant="secondary" disabled={act.isPending || !z!.prizes.length} onClick={() => act.mutate({ action: "take_prize" })}>Take prize</Button>
        </>}
      </div>
      {state && z && <>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
          <Badge>Turn {state.turn}</Badge>
          <span>{state.mulligans} mulligan{state.mulligans === 1 ? "" : "s"}</span>
          <span>Deck {z.deck.length}</span><span>Prizes {z.prizes.length}</span><span>Discard {z.discard.length}</span>
          {state.deck_out && <span className="text-danger">deck out</span>}
        </div>
        <div><div className="mb-1 text-xs font-medium text-muted">Hand ({z.hand.length}) · click a card to discard it</div>
          <div className="flex flex-wrap gap-1.5">{z.hand.map((s) => <Face key={s} c={cards[s]} label={`Discard ${cards[s].name}`} onClick={() => act.mutate({ action: "discard", slot: s })} />)}</div></div>
        <div><div className="mb-1 text-xs font-medium text-muted">Discard ({z.discard.length})</div>
          <div className="flex flex-wrap gap-1">{z.discard.map((s) => <span key={s} className="rounded border border-line px-1.5 py-0.5 text-xs">{cards[s].name}</span>)}</div></div>
        <div className="flex flex-wrap gap-1" aria-label="Prizes">{z.prizes.map((s) =>
          <span key={s} className="flex h-10 w-7 items-center justify-center rounded border border-line bg-surface text-xs text-muted">P</span>)}</div>
        <ul aria-label="Game log" className="max-h-24 overflow-auto text-xs text-muted">{[...state.log].reverse().map((l, i) => <li key={i}>{l}</li>)}</ul>
      </>}
      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-2">
        <Button size="sm" variant="ghost" disabled={odds.isPending} onClick={() => odds.mutate()}>Run 5000 simulations</Button>
        {odds.data && <span className="num text-xs">Basic in opening hand {pct(odds.data.p_basic_opening)} · energy by turn 2 {pct(odds.data.p_energy_turn2)} · Basic + energy in opening {pct(odds.data.p_basic_and_energy_opening)} · {odds.data.mean_mulligans.toFixed(2)} mulligans on average ({odds.data.n} sims)</span>}
      </div>
      {err && <p role="alert" className="text-danger">{err.message}</p>}
    </section>);
}
