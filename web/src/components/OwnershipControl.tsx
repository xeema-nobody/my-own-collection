import { OWNERSHIP_LABEL, type Ownership, type OwnershipScope } from "../lib/ownership";
import { SegmentedControl } from "./ui";

type Props =
  /** `pick`: Own | Selling choice inside an add form (the parent keeps the state, usually through `useOwnership`). */
  | { variant: "pick"; value: Ownership; onChange: (v: Ownership) => void }
  /** `filter`: All | Own | Selling list filter. */
  | { variant: "filter"; value: OwnershipScope; onChange: (v: OwnershipScope) => void };

/** One ownership control in two forms (Step 20E: merged from OwnershipPick and OwnershipSwitch). */
export default function OwnershipControl(p: Props) {
  if (p.variant === "filter") {
    return <SegmentedControl label="Ownership" value={p.value} onChange={p.onChange}
      options={[{ value: "all", label: "All" }, { value: "own", label: "Own" }, { value: "selling", label: "Selling" }]} />;
  }
  return (
    <div className="space-y-1">
      <SegmentedControl label="Ownership" value={p.value} onChange={p.onChange}
        options={(["selling", "own"] as const).map((o) => ({ value: o, label: OWNERSHIP_LABEL[o] }))} />
      <p className="text-xs text-muted">{p.value === "own" ? "Your own collection: never listed or sold until you move it to Selling." : "For sale: counts in the selling stock value."}</p>
    </div>);
}

export const OwnershipPick = (p: Omit<Extract<Props, { variant: "pick" }>, "variant">) => <OwnershipControl variant="pick" {...p} />;
export const OwnershipSwitch = (p: Omit<Extract<Props, { variant: "filter" }>, "variant">) => <OwnershipControl variant="filter" {...p} />;
