import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type CollectionRow } from "../../lib/api";
import { parseEuros } from "../../lib/money";
import { Button, MoneyInput } from "../ui";
import { StackSection } from "./StackSection";

export default function UnitPrice({ i }: { i: CollectionRow }) {
  const qc = useQueryClient();
  const [v, setV] = useState(i.value != null ? String(i.value / i.quantity / 100) : "");
  const save = useMutation({ mutationFn: () => api.setUnitPrice(i.id, parseEuros(v)!),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["collection"] }) });
  const ok = v.trim() !== "" && Number.isFinite(Number(v.replace(",", "."))) && Number(v.replace(",", ".")) >= 0;
  return (
    <StackSection label="Price" title="Price per unit">
      <div className="flex items-end gap-2"><div className="w-32"><MoneyInput aria-label="Unit price (€)" value={v} onChange={setV} /></div>
        <Button size="sm" disabled={!ok || save.isPending} onClick={() => save.mutate()}>Save price</Button></div>
      <p className="text-xs text-muted">You set this price; it is used for the value of every unit of this item.</p>
      {save.error && <p role="alert" className="text-danger">{String((save.error as Error).message)}</p>}
    </StackSection>);
}
