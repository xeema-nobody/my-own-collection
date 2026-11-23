import { placeOptions, usePlaces } from "../lib/place";
import { Select } from "./ui";

/** Optional place for the copies being added (tree order, indented). "" = no place. The parent keeps the state,
 *  usually through `usePlacePick` (remembered per device). A remembered place that no longer exists reads as none. */
export default function PlacePicker({ value, onChange, label = "Place" }: { value: string; onChange: (v: string) => void; label?: string }) {
  const q = usePlaces();
  const options = placeOptions(q.data ?? []);
  const known = options.some((o) => o.value === value);
  return (
    <div className="space-y-1">
      <div className="text-xs text-muted">{label}</div>
      <Select aria-label={label} value={known ? value : ""} onChange={onChange} options={options} allLabel="No place" placeholder="No place" />
      {options.length === 0 && !q.isLoading && <p className="text-xs text-muted">No places yet: create boxes and binders on the Places page.</p>}
    </div>);
}
