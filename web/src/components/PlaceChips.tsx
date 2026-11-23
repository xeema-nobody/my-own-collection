import { Badge } from "./ui";

type Row = { quantity: number; unplaced?: number; places?: { place_id: string; path: string; quantity: number }[] };

/** Where the copies of a row are: one chip per place (path as tooltip), "+n no place" when only some are placed. */
export default function PlaceChips({ i, max = 2 }: { i: Row; max?: number }) {
  const ps = i.places ?? [];
  if (ps.length === 0) return <span className="text-xs text-muted">no place</span>;
  const shown = ps.slice(0, max);
  const leaf = (p: string) => p.split(" / ").pop();
  return (
    <span className="inline-flex flex-wrap items-center gap-1" aria-label="Places">
      {shown.map((p) => <Badge key={p.place_id} title={p.path}>{i.quantity > 1 || ps.length > 1 ? `${p.quantity}× ` : ""}{leaf(p.path)}</Badge>)}
      {ps.length > max && <Badge title={ps.slice(max).map((p) => `${p.quantity}× ${p.path}`).join(", ")}>+{ps.length - max}</Badge>}
      {(i.unplaced ?? 0) > 0 && <span className="text-xs text-muted">{i.unplaced} no place</span>}
    </span>);
}
