import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Button, Stepper } from "../ui";

/** Move raw copies of a stack to the Deck cards inventory (out of collection value, P/L and selling). */
export default function MoveToDeck({ id, quantity, name, onDone }: { id: string; quantity: number; name: string; onDone?: () => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [n, setN] = useState(quantity);
  const m = useMutation({
    mutationFn: () => api.collectionToDeck(id, n),
    onSuccess: () => { for (const k of ["collection", "dashboard", "deck-cards"]) qc.invalidateQueries({ queryKey: [k] }); setOpen(false); onDone?.(); },
  });
  if (!open) return <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>Move to Deck cards</Button>;
  return (
    <form className="space-y-2 rounded border border-line p-3 text-sm" aria-label="Move to Deck cards" onSubmit={(e) => { e.preventDefault(); m.mutate(); }}>
      <div className="font-medium">Move {name} to Deck cards</div>
      <p className="text-xs text-muted">These copies leave the collection value and P/L. Their cost and condition are kept in the move log only.</p>
      <div className="flex items-center gap-3"><Stepper label="copies to move" value={n} min={1} max={quantity} onChange={setN} />
        <Button type="submit" size="sm" disabled={m.isPending}>Move {n}</Button>
        <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button></div>
      {m.error && <p role="alert" className="text-danger">{(m.error as Error).message}</p>}
    </form>);
}
