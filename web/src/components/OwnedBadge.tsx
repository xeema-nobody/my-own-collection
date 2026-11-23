import { Badge } from "./ui";

type Where = { source: "collection" | "deck"; quantity: number; grader: string | null; grade: string | null; places: { place_id: string; path: string; quantity: number }[]; unplaced: number };
export type OwnInfo = { copies: number; where: Where[] } | null;
type Row = { ownership?: string; own?: OwnInfo };

const leaf = (p: string) => p.split(" / ").pop();

/** Is this selling / deck row's card in the own collection (any copy, any grader / grade)? Where does that own copy sit?
 * Own rows show nothing (they are the own copy). */
export default function OwnedBadge({ i }: { i: Row }) {
  if (i.ownership === "own" || i.own === undefined) return null;
  if (!i.own) return <span className="text-xs text-muted" aria-label="Not in own collection">not in own</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1" aria-label="In own collection">
      <Badge tone="accent" title={`${i.own.copies} in your own collection`}>Own ×{i.own.copies}</Badge>
      {i.own.where.map((w, n) => (
        <span key={n} className="text-xs text-muted">
          {w.grader ? `${w.grader} ${w.grade ?? ""} ` : ""}{w.source === "deck" ? "deck card " : ""}
          {w.places.length === 0 && w.unplaced > 0 ? "no place" : w.places.map((p) => <Badge key={p.place_id} title={p.path}>{w.quantity > 1 || w.places.length > 1 ? `${p.quantity}× ` : ""}{leaf(p.path)}</Badge>)}
          {w.places.length > 0 && w.unplaced > 0 && ` +${w.unplaced} no place`}
        </span>))}
    </span>);
}
