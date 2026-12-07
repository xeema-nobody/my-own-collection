import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { ActionError, Button, InlineAction, Stepper } from "../ui";
import { afterStackChange } from "../../lib/invalidate";

/** Move raw copies of a stack to the Deck cards inventory (out of collection value, P/L and selling). */
export default function MoveToDeck({ id, quantity, name, onDone }: { id: string; quantity: number; name: string; onDone?: () => void }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [n, setN] = useState(quantity);
  const m = useMutation({
    mutationFn: () => api.collectionToDeck(id, n),
    onSuccess: () => { afterStackChange(qc); setOpen(false); onDone?.(); },
  });
  if (!open) return <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>Move to Deck cards</Button>;
  return (
    <InlineAction compact label="Move to Deck cards" title={<>Move {name} to Deck cards</>} onSubmit={() => m.mutate()}>
      <p className="text-xs text-muted">These copies leave the collection value and P/L. Their cost and condition are kept in the move log only.</p>
      <div className="flex items-center gap-3"><Stepper label="copies to move" value={n} min={1} max={quantity} onChange={setN} />
        <Button type="submit" size="sm" disabled={m.isPending}>Move {n}</Button>
        <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button></div>
      <ActionError compact error={m.error} />
    </InlineAction>);
}
