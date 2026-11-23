import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type PlaceMoveResult } from "../lib/api";
import { usePlacePick } from "../lib/place";
import PlacePicker from "./PlacePicker";
import { Button, Drawer, Stepper } from "./ui";

export type PlaceRow = { id: string; quantity: number; name: string };

/** Bulk bar button + drawer: put the picked stacks in a place (or take them out of it). Each row can move fewer
 *  copies than it holds (the stack is split); unplaced copies go first, then copies in other places. */
export function BulkMoveToPlace({ source, rows, onDone }: { source: "collection" | "deck"; rows: PlaceRow[]; onDone?: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>Move to place</Button>
      {open && <MoveToPlaceDrawer source={source} rows={rows} onClose={() => setOpen(false)} onDone={() => { setOpen(false); onDone?.(); }} />}
    </>);
}

function MoveToPlaceDrawer({ source, rows, onClose, onDone }: { source: "collection" | "deck"; rows: PlaceRow[]; onClose: () => void; onDone: () => void }) {
  const qc = useQueryClient();
  const [place, setPlace] = usePlacePick();
  const [qty, setQty] = useState<Record<string, number>>({});
  const n = (r: PlaceRow) => qty[r.id] ?? r.quantity;
  const [res, setRes] = useState<PlaceMoveResult | null>(null);
  const move = useMutation({
    mutationFn: () => api.moveToPlace(source, rows.map((r) => ({ id: r.id, quantity: n(r) })), place || null),
    onSuccess: (r) => {
      for (const k of ["collection", "deck-cards", "places", "dashboard"]) qc.invalidateQueries({ queryKey: [k] });
      setRes(r);
      if (!r.failed) onDone();
    } });
  const failed = new Map((res?.results ?? []).filter((x) => !x.ok).map((x) => [x.id, x.error]));
  return (
    <Drawer open onClose={onClose} title={`Move to place · ${rows.length} stack${rows.length === 1 ? "" : "s"}`}>
      <div className="space-y-4 text-sm">
        <PlacePicker value={place} onChange={setPlace} label="Move to" />
        <ul className="divide-y divide-line rounded border border-line" aria-label="Stacks to move">
          {rows.map((r) => (
            <li key={r.id} className="flex items-center justify-between gap-3 px-3 py-2">
              <div className="min-w-0"><div className="truncate">{r.name}</div>{failed.has(r.id) && <div role="alert" className="text-xs text-danger">{failed.get(r.id)}</div>}</div>
              {r.quantity > 1
                ? <Stepper label={`copies of ${r.name}`} value={n(r)} min={1} max={r.quantity} onChange={(v) => setQty((q) => ({ ...q, [r.id]: v }))} />
                : <span className="num text-muted">×1</span>}
            </li>))}
        </ul>
        <p className="text-xs text-muted">{place ? "Copies that are not placed yet go first, then copies from other places." : "The copies are taken out of their places (they stay in your collection)."}</p>
        <div className="flex items-center gap-3">
          <Button disabled={move.isPending} onClick={() => move.mutate()}>{place ? "Move" : "Take out of place"}</Button>
          {move.error && <span role="alert" className="text-danger">{(move.error as Error).message}</span>}
          {res && res.failed > 0 && <span role="alert" className="text-danger">{res.moved} moved, {res.failed} failed</span>}
        </div>
      </div>
    </Drawer>);
}
