import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, money, ago, type CollectionRow } from "../../lib/api";
import AcquiredForm, { acqLabel } from "../AcquiredForm";
import { Badge, Button } from "../ui";
import { StackSection } from "./StackSection";

const fmtAcq = (a: any) => a ? `${acqLabel(a.type)} · ${a.price == null ? "no price" : money(a.price, a.currency)}${a.date ? ` · ${a.date}` : ""}${a.source ? ` · ${a.source}` : ""}` : "nothing";

/** Edit cost + acquisition of one stack, with the edit log (each row can be restored). */
export default function CostSection({ i }: { i: CollectionRow }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const hist = useQuery({ queryKey: ["stack-history", i.id], queryFn: () => api.stackHistory(i.id) });
  const done = () => { qc.invalidateQueries({ queryKey: ["collection"] }); qc.invalidateQueries({ queryKey: ["stack-history", i.id] }); };
  const save = useMutation({ mutationFn: (acquired: any) => api.patchStack(i.id, { acquired }), onSuccess: () => { done(); setOpen(false); } });
  const restore = useMutation({ mutationFn: (eid: string) => api.restoreEdit(i.id, eid), onSuccess: done });
  const a = i.acquired;
  return (
    <StackSection label="Cost and acquisition" gap={2}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">Cost &amp; acquisition</h3>
        <Button variant="secondary" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Cancel" : "Edit cost"}</Button>
      </div>
      <div className="text-muted">{a ? <>{fmtAcq(a)} <span className="num">(×{i.quantity} = {money(i.cost)})</span>{a.bundle_id && <> <Badge tone="accent" title="This cost is this item's share of one bundle price">Bundle</Badge></>}</> : "No cost recorded."}</div>
      {open && <AcquiredForm key={`${i.id}-${JSON.stringify(a)}`} initial={a} qty={i.quantity} busy={save.isPending} onSubmit={(p) => save.mutate(p)} />}
      {save.error && <div role="alert" className="text-danger">{String((save.error as Error).message)}</div>}
      {(hist.data?.length ?? 0) > 0 && <details className="text-xs text-muted">
        <summary className="cursor-pointer">Edit history ({hist.data!.length})</summary>
        <ul className="mt-1 divide-y divide-line">
          {hist.data!.map((e) => <li key={e.id} className="flex flex-wrap items-center gap-2 py-1">
            <span className="w-16">{ago(e.at)}</span><Badge>{e.action}</Badge>
            <span className="min-w-0 flex-1">{fmtAcq(e.before)} → {fmtAcq(e.after)}</span>
            <Button variant="ghost" size="sm" disabled={restore.isPending} aria-label={`Restore previous value from ${e.action} ${ago(e.at)}`} onClick={() => restore.mutate(e.id)}>Restore previous</Button>
          </li>)}
        </ul></details>}
    </StackSection>);
}
