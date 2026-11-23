import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type OwnershipMoveResult } from "../lib/api";
import { OWNERSHIP_LABEL, opposite, type Ownership } from "../lib/ownership";
import { Button, Stepper } from "./ui";

export type OwnershipKind = "collection" | "deck";

function useMove(kind: OwnershipKind, onDone?: (r: OwnershipMoveResult) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { moves: { id: string; quantity?: number }[]; to: Ownership }) => api.moveOwnership(kind, v.moves, v.to),
    onSuccess: (r) => { for (const k of ["collection", "deck-cards", "dashboard", "decks", "sales"]) qc.invalidateQueries({ queryKey: [k] }); onDone?.(r); },
  });
}
const firstError = (r?: OwnershipMoveResult) => r?.results.find((x) => !x.ok)?.error;

/** Move copies of one row to the other side. Quantity-aware: moving part of a stack splits it, stacks merge by key. */
export function MoveOwnership({ kind, id, quantity, ownership, name, onDone }: {
  kind: OwnershipKind; id: string; quantity: number; ownership: Ownership; name: string; onDone?: () => void }) {
  const to = opposite(ownership);
  const [n, setN] = useState(quantity);
  const m = useMove(kind, (r) => { if (!r.failed) onDone?.(); });
  const err = (m.error as Error | null)?.message ?? firstError(m.data);
  return (
    <form className="space-y-2 rounded border border-line p-3 text-sm" aria-label={`Move to ${OWNERSHIP_LABEL[to]}`}
      onSubmit={(e) => { e.preventDefault(); m.mutate({ moves: [{ id, quantity: n }], to }); }}>
      <div className="font-medium">Move {name} to {OWNERSHIP_LABEL[to]}</div>
      <p className="text-xs text-muted">{to === "own"
        ? "These copies leave the selling stock and cannot be listed, published or packed until you move them back."
        : "These copies join the selling stock and count in its value."}</p>
      <div className="flex items-center gap-3">
        {quantity > 1 && <Stepper label="copies to move" value={n} min={1} max={quantity} onChange={setN} />}
        <Button type="submit" size="sm" variant="secondary" disabled={m.isPending}>Move {quantity > 1 ? n : ""} to {OWNERSHIP_LABEL[to]}</Button>
      </div>
      {err && <p role="alert" className="text-danger">{err}</p>}
    </form>);
}

/** Bulk bar buttons: move every picked stack (whole stacks) to Own or to Selling. */
export function BulkMoveOwnership({ kind, ids, onDone }: { kind: OwnershipKind; ids: string[]; onDone?: () => void }) {
  const m = useMove(kind, (r) => { if (!r.failed) onDone?.(); });
  const go = (to: Ownership) => m.mutate({ moves: ids.map((id) => ({ id })), to });
  const err = (m.error as Error | null)?.message ?? firstError(m.data);
  return (
    <>
      <Button size="sm" variant="secondary" disabled={m.isPending} onClick={() => go("own")}>Move to Own</Button>
      <Button size="sm" variant="secondary" disabled={m.isPending} onClick={() => go("selling")}>Move to Selling</Button>
      {m.data && m.data.failed > 0 && <span role="alert" className="text-danger">{m.data.moved} moved, {m.data.failed} failed: {err}</span>}
      {m.error && <span role="alert" className="text-danger">{(m.error as Error).message}</span>}
    </>);
}
