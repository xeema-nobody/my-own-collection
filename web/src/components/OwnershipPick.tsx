import { OWNERSHIP_LABEL, type Ownership } from "../lib/ownership";
import { SegmentedControl } from "./ui";

/** Own | Selling choice inside an add form (the parent keeps the state, usually through `useOwnership`). */
export default function OwnershipPick({ value, onChange }: { value: Ownership; onChange: (v: Ownership) => void }) {
  return (
    <div className="space-y-1">
      <SegmentedControl label="Ownership" value={value} onChange={onChange}
        options={(["selling", "own"] as const).map((o) => ({ value: o, label: OWNERSHIP_LABEL[o] }))} />
      <p className="text-xs text-muted">{value === "own" ? "Your own collection: never listed or sold until you move it to Selling." : "For sale: counts in the selling stock value."}</p>
    </div>);
}
