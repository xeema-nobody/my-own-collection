import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Badge, Button, Input } from "../ui";

/** Free (unreserved) Deck cards, searchable; `onAdd` puts one more copy into the deck. */
export default function FreeCardPicker({ taken, onAdd, busy }: { taken: Record<string, number>; onAdd: (stackId: string) => void; busy: boolean }) {
  const [q, setQ] = useState("");
  const list = useQuery({ queryKey: ["deck-cards", "free-picker", q], placeholderData: keepPreviousData,
    queryFn: () => api.deckCards({ q: q.trim() || undefined, reservation: "free", sort: "name", order: "asc", page_size: 30 }) });
  const items = list.data?.items ?? [];
  return (
    <div className="space-y-2">
      <Input aria-label="Search free cards" placeholder="Search free deck cards" value={q} onChange={(e) => setQ(e.target.value)} />
      {list.data && items.length === 0 && <p className="text-sm text-muted">No free cards match.</p>}
      <ul className="max-h-96 divide-y divide-line overflow-auto rounded border border-line">{items.map((i: any) => {
        const left = (i.free ?? i.quantity) - (taken[i.id] ?? 0);
        return <li key={i.id} className="flex items-center gap-2 p-2 text-sm">
          {i.card?.images?.small && <img src={i.card.images.small} alt="" className="h-10 rounded" />}
          <div className="min-w-0 flex-1"><div className="truncate font-medium">{i.card?.name ?? i.card_id}</div>
            <div className="truncate text-xs text-muted">{i.card?.set?.name} · #{i.card?.number} · {i.card?.supertype}</div></div>
          <Badge>{`free ${Math.max(left, 0)}`}</Badge>
          <Button size="sm" variant="secondary" disabled={busy || left <= 0} aria-label={`Add ${i.card?.name ?? i.card_id}`} onClick={() => onAdd(i.id)}>Add</Button>
        </li>;
      })}</ul>
    </div>);
}
