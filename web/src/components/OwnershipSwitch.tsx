import type { OwnershipScope } from "../lib/ownership";
import { SegmentedControl } from "./ui";

/** All | Own | Selling list filter. */
export default function OwnershipSwitch({ value, onChange }: { value: OwnershipScope; onChange: (v: OwnershipScope) => void }) {
  return <SegmentedControl label="Ownership" value={value} onChange={onChange}
    options={[{ value: "all", label: "All" }, { value: "own", label: "Own" }, { value: "selling", label: "Selling" }]} />;
}
