import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { afterStackChange } from "../../lib/invalidate";
import { COPY_CONDITIONS } from "../../lib/conditions";
import { Select } from "../ui";

/** Condition select of one copy of a stack (`copy` left out = the only copy). Used by the sale panel (Selling) and the Own copies list. */
export default function CopyConditionSelect({ id, copy, condition }: { id: string; copy?: number; condition: string }) {
  const qc = useQueryClient();
  const sfx = copy ? ` copy ${copy}` : "";
  const set = useMutation({ mutationFn: (v: string) => api.setCopyCondition(id, copy ?? 1, v), onSuccess: () => afterStackChange(qc) });
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-muted">Condition</span>
      <div className="w-24"><Select aria-label={`Condition${sfx}`} value={condition} onChange={(v) => v !== condition && set.mutate(v)} options={COPY_CONDITIONS.map((c) => ({ value: c, label: c }))} /></div>
      {set.error && <span role="alert" className="text-xs text-danger">{(set.error as Error).message}</span>}
    </div>);
}
