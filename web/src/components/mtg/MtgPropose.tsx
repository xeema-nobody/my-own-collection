import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, money, type DeckPower, type MtgCandidate, type MtgHint } from "../../lib/api";
import { Badge, Button, Checkbox, Field, Select } from "../ui";
import CommanderPicker from "./CommanderPicker";

const POWERS: DeckPower[] = ["casual", "mid", "strong"];

/** Commander proposals: pick a commander (and partner), power, then up to 3 candidates with why-list and one-card-away hints. Read only until Accept. */
export default function MtgPropose({ onAccepted }: { onAccepted: (id: string) => void }) {
  const qc = useQueryClient();
  const [cmds, setCmds] = useState<string[]>([]);
  const [power, setPower] = useState<DeckPower>("mid");
  const [count, setCount] = useState("3");
  const [singles, setSingles] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [wished, setWished] = useState<Record<string, boolean>>({});
  const run = useMutation({ mutationFn: (seed?: number) => api.mtgPropose({ commanders: cmds, power, count: Number(count), seed, singles }), onSuccess: () => setOpen(null) });
  const accept = useMutation({ mutationFn: (c: MtgCandidate) => api.mtgAccept(c),
    onSuccess: (d) => { qc.invalidateQueries({ queryKey: ["mtg-decks"] }); qc.invalidateQueries({ queryKey: ["deck-cards"] }); onAccepted(d.id); } });
  const wish = useMutation({ mutationFn: (h: MtgHint) => api.addWish({ card_id: h.card_id, variant: h.variant ?? undefined }),
    onSuccess: (_, h) => { setWished((w) => ({ ...w, [h.card_id]: true })); qc.invalidateQueries({ queryKey: ["wishlist"] }); } });
  const out = run.data;
  return (
    <section aria-label="Propose decks" className="space-y-3 rounded border border-line p-3">
      <p className="text-sm text-muted">Builds Commander decks from your <b>free</b> Deck cards (and Singles, when ticked) inside the commander's colour identity. Nothing is created or reserved until you accept one.</p>
      <Checkbox label="Include Singles from my collection (raw, not on a sale list)" checked={singles} onChange={(e) => { setSingles(e.target.checked); setCmds([]); }} />
      <CommanderPicker key={String(singles)} onChange={setCmds} singles={singles} />
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (cmds.length) run.mutate(undefined); }}>
        <Field label="Power"><Select aria-label="Proposal power" value={power} onChange={(v) => setPower(v as DeckPower)} options={POWERS.map((v) => ({ value: v, label: v }))} /></Field>
        <Field label="Candidates"><Select aria-label="Candidates" value={count} onChange={setCount} options={["1", "2", "3"].map((v) => ({ value: v, label: v }))} /></Field>
        <Button type="submit" disabled={!cmds.length || run.isPending}>{run.isPending ? "Proposing…" : "Propose"}</Button>
        {out && <Button type="button" variant="secondary" disabled={run.isPending} onClick={() => run.mutate(1 + Math.floor(Math.random() * 2 ** 30))}>Regenerate</Button>}
      </form>
      {(run.error || accept.error || wish.error) && <p role="alert" className="text-sm text-danger">{((run.error ?? accept.error ?? wish.error) as Error).message}</p>}
      {out && out.candidates.length === 0 && <p className="text-sm">No candidates.</p>}
      <div className="grid gap-3 lg:grid-cols-2">{out?.candidates.map((c, i) => (
        <article key={i} aria-label={`Candidate ${i + 1}`} className="space-y-2 rounded border border-line p-3">
          <div className="flex items-start justify-between gap-2">
            <div><div className="font-medium">#{i + 1} {c.name}</div><div className="text-xs text-muted">{c.power} · identity {c.identity.join("") || "colourless"}{c.theme ? ` · ${c.theme}` : ""}</div></div>
            <Badge tone={c.ready ? "ok" : "warn"}>{c.ready ? "Ready" : "Not ready"}</Badge>
          </div>
          <ul aria-label={`Why candidate ${i + 1}`} className="list-disc space-y-0.5 pl-5 text-xs">{c.why.map((w, k) => <li key={k}>{w}</li>)}</ul>
          <p className="text-sm">{c.verdict}</p>
          <div className="flex flex-wrap gap-1.5 text-xs">
            <Badge tone="accent">{c.total} cards</Badge>
            <Badge>{Object.values(c.basic_fill).reduce((a, n) => a + n, 0)} free basics</Badge>
            <Badge>{c.estimate.value == null ? "no price" : money(c.estimate.value)}</Badge>
            {c.missing > 0 && <Badge tone="warn">{c.missing} slots missing</Badge>}
          </div>
          {!!c.hints.length && (
            <div aria-label={`One card away ${i + 1}`} className="rounded border border-line p-2 text-xs"><b>One card away</b>
              <ul className="mt-1 space-y-1">{c.hints.map((h) => (
                <li key={h.card_id} className="flex flex-wrap items-center gap-2"><span><b>{h.name}</b> <span className="text-muted">{h.why}</span></span>
                  <Button size="sm" variant="secondary" disabled={wished[h.card_id] || wish.isPending} onClick={() => wish.mutate(h)}>{wished[h.card_id] ? "On wishlist" : "Add to wishlist"}</Button></li>))}</ul></div>)}
          {!!c.left_out.length && (
            <details aria-label={`Not used and why ${i + 1}`} className="rounded border border-line p-2 text-xs">
              <summary className="cursor-pointer text-muted">Not used and why ({c.left_out.length})</summary>
              <ul className="mt-1 max-h-40 space-y-0.5 overflow-auto">{c.left_out.map((l) => <li key={l.name}><b>{l.name}</b>: <span className="text-muted">{l.why}</span></li>)}</ul></details>)}
          <button type="button" className="text-xs text-accent" onClick={() => setOpen(open === i ? null : i)}>{open === i ? "Hide cards" : `Show cards (${c.cards.length})`}</button>
          {open === i && <ul className="max-h-48 overflow-auto text-xs">{c.cards.map((e) => <li key={e.stack_id ?? e.name}>{e.quantity} × {e.name}{e.source === "collection" ? <span className="text-muted"> (Single)</span> : null}{e.virtual ? <span className="text-muted"> (free basic)</span> : null}</li>)}</ul>}
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" disabled={accept.isPending} onClick={() => accept.mutate(c)}>Accept this deck</Button>
          </div>
          <p className="text-xs text-muted">Accepting keeps the cards in Deck cards, reserved for this deck. Dissolve deck frees them.</p>
        </article>))}</div>
    </section>);
}
