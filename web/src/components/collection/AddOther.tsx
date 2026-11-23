import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type AcquiredPatch } from "../../lib/api";
import AcquiredForm from "../AcquiredForm";
import OwnershipPick from "../OwnershipPick";
import PlacePicker from "../PlacePicker";
import { usePlacePick } from "../../lib/place";
import { useOwnership } from "../../lib/ownership";
import { errorText } from "../QueryState";
import { Button, Drawer, Field, Input } from "../ui";

/** Add a manual item (sleeves, accessories...): a name and a price per unit that you set yourself. */
export default function AddOther({ open, onClose }: { open: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [qty, setQty] = useState("1");
  const [acq, setAcq] = useState<AcquiredPatch>({});
  const [err, setErr] = useState<string | null>(null);
  const [ownership, setOwnership] = useOwnership();
  const [place, setPlace] = usePlacePick();
  const cents = (v: string) => { const n = Number(v.trim().replace(",", ".")); return v.trim() !== "" && Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : null; };
  const add = useMutation({
    mutationFn: () => api.addOther({ name: name.trim(), unit_price: cents(price), quantity: parseInt(qty, 10),
      acquired: Object.keys(acq).length ? acq : null, ownership, place_id: place || null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["collection"] }); setName(""); setPrice(""); setQty("1"); onClose(); },
    onError: (e) => setErr(errorText(e)),
  });
  function submit() {
    if (!name.trim()) return setErr("Name is required");
    if (price.trim() !== "" && cents(price) === null) return setErr("Price must be a number of euros");
    if (!(parseInt(qty, 10) >= 1)) return setErr("Quantity must be at least 1");
    setErr(null);
    add.mutate();
  }
  return (
    <Drawer open={open} onClose={onClose} title="Add item">
      <div className="space-y-3">
        <OwnershipPick value={ownership} onChange={setOwnership} />
        <PlacePicker value={place} onChange={setPlace} />
        <Field label="Name"><Input aria-label="Name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Ultra Pro sleeves" /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Price per unit (€)"><Input aria-label="Price per unit" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="no price yet" /></Field>
          <Field label="Quantity"><Input aria-label="Quantity" inputMode="numeric" value={qty} onChange={(e) => setQty(e.target.value)} /></Field>
        </div>
        <AcquiredForm hideSubmit initial={{ type: "purchased", price: null, currency: "EUR", date: null, source: null }} qty={parseInt(qty, 10) || 1} onChange={setAcq} />
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        <div className="flex justify-end gap-2"><Button variant="ghost" type="button" onClick={onClose}>Cancel</Button>
          <Button type="button" disabled={add.isPending} onClick={submit}>Add to collection</Button></div>
      </div>
    </Drawer>
  );
}
