import { useQuery } from "@tanstack/react-query";
import { api, photoUrl, type Photo } from "../../lib/api";
import { copyCondition } from "../../lib/conditions";
import CopyConditionSelect from "./CopyConditionSelect";
import { StackSection } from "./StackSection";

/** Copies of an Own raw stack: a condition select per copy (the sale panel with the same select is not shown for Own rows). */
export default function CopyConditions({ id, quantity, condition, copy_conditions }: {
  id: string; quantity: number; condition?: string | null; copy_conditions?: Record<string, string> | null }) {
  const photos = useQuery({ queryKey: ["photos", id], enabled: quantity > 1, queryFn: () => api.photos(id) }).data;
  const covers = (c: number) => (Array.isArray(photos) ? photos : []).filter((p: Photo) => (p.copy ?? 1) === c).map((p) => p.id).slice(0, 2);
  return (
    <StackSection label="Copies" title={quantity > 1 ? `Copies · ${quantity}` : "Condition"} gap={2}>
      {Array.from({ length: Math.max(quantity, 1) }, (_, k) => k + 1).map((c) => (
        <div key={c} className="flex items-center gap-3" aria-label={`Copy ${c}`}>
          {quantity > 1 && <><span className="w-14 text-sm">Copy {c}</span>
            <div className="flex w-20 gap-1">{covers(c).map((t) => <img key={t} src={photoUrl(t, "thumb")} alt="" className="h-10 w-7 rounded border border-line object-cover" />)}</div></>}
          <CopyConditionSelect id={id} copy={quantity > 1 ? c : undefined} condition={copyCondition({ condition, copy_conditions }, c) ?? "NM"} />
        </div>))}
    </StackSection>);
}
