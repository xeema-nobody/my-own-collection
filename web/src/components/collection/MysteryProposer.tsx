import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Dices } from "lucide-react";
import { api, money, type MysteryProposal, type MysteryType } from "../../lib/api";
import { errorText } from "../QueryState";
import { Badge, Button, Checkbox, Drawer, Field, Input, Select } from "../ui";

const TYPES: { value: MysteryType; label: string }[] = [{ value: "booster", label: "Booster (singles + deck cards)" }, { value: "box", label: "Box (also sealed products)" }];
const cents = (v: string) => { const n = Number(v.trim().replace(",", ".")); return v.trim() !== "" && Number.isFinite(n) && n > 0 ? Math.round(n * 100) : null; };
const pct = (v: string) => { const n = parseInt(v, 10); return Number.isFinite(n) && n >= 1 && n <= 100 ? n : null; };

/** Propose a mystery booster / box: you set the price, the picker draws random Selling items worth ~70-85 % of it. Nothing moves until Accept. */
export default function MysteryProposer({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated?: (id: string) => void }) {
  const qc = useQueryClient();
  const settings = useQuery({ queryKey: ["mystery", "settings"], queryFn: api.mysterySettings, enabled: open });
  const [type, setType] = useState<MysteryType>("booster");
  const [slabs, setSlabs] = useState(false);
  const [price, setPrice] = useState("");
  const [lo, setLo] = useState("");
  const [hi, setHi] = useState("");
  const [res, setRes] = useState<MysteryProposal | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { if (settings.data && lo === "" && hi === "") { setLo(String(settings.data.ratio_min)); setHi(String(settings.data.ratio_max)); } }, [settings.data, lo, hi]);
  const body = (seed?: number) => ({ type, price: cents(price)!, include_slabs: slabs, seed, ratio_min: pct(lo) ?? undefined, ratio_max: pct(hi) ?? undefined });
  const propose = useMutation({ mutationFn: (seed?: number) => api.mysteryPropose(body(seed)), onSuccess: setRes, onError: (e) => setErr(errorText(e)) });
  const accept = useMutation({
    mutationFn: () => api.mysteryCreate({ type, price: cents(price)!, include_slabs: slabs, picks: res!.picks.map((p) => ({ source: p.source, stack_id: p.stack_id, quantity: p.quantity })) }),
    onSuccess: (p) => { for (const k of ["collection", "mystery", "deck-cards", "places", "dashboard"]) qc.invalidateQueries({ queryKey: [k] }); setRes(null); onCreated?.(p.id); onClose(); },
    onError: (e) => setErr(errorText(e)),
  });
  const saveRatio = useMutation({ mutationFn: () => api.mysterySettingsPut({ ratio_min: pct(lo)!, ratio_max: pct(hi)! }), onSuccess: () => qc.invalidateQueries({ queryKey: ["mystery", "settings"] }), onError: (e) => setErr(errorText(e)) });
  function run(seed?: number) {
    if (cents(price) === null) return setErr("Price must be a number of euros above 0");
    if (pct(lo) === null || pct(hi) === null || pct(lo)! > pct(hi)!) return setErr("Ratio must be two percentages 1-100, low not above high");
    setErr(null);
    propose.mutate(seed);
  }
  const reroll = () => run(Math.floor(Math.random() * 2 ** 31));
  const changed = (fn: () => void) => { fn(); setRes(null); };
  return (
    <Drawer open={open} onClose={onClose} title="New mystery product">
      <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Type"><Select aria-label="Mystery type" value={type} onChange={(v) => changed(() => setType(v as MysteryType))} options={TYPES} /></Field>
          <Field label="Price (€)"><Input aria-label="Mystery price" inputMode="decimal" value={price} onChange={(e) => changed(() => setPrice(e.target.value))} placeholder="what the buyer pays" /></Field>
        </div>
        <Checkbox label="Allow slabs (graded cards)" checked={slabs} onChange={(e) => changed(() => setSlabs(e.target.checked))} />
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Contents worth, % of price: from"><Input aria-label="Ratio from" className="w-20" inputMode="numeric" value={lo} onChange={(e) => changed(() => setLo(e.target.value))} /></Field>
          <Field label="to"><Input aria-label="Ratio to" className="w-20" inputMode="numeric" value={hi} onChange={(e) => changed(() => setHi(e.target.value))} /></Field>
          <Button variant="ghost" size="sm" disabled={saveRatio.isPending || pct(lo) === null || pct(hi) === null} onClick={() => saveRatio.mutate()}>Save as default</Button>
        </div>
        <p className="text-xs text-muted">Only Selling items with a price are drawn: not own, not on a sale list or in the publish queue, not reserved by a deck. Nothing moves until you accept.</p>
        <div className="flex gap-2">
          <Button disabled={propose.isPending} onClick={() => run()}>Propose</Button>
          {res && <Button variant="secondary" disabled={propose.isPending} onClick={reroll}><Dices size={14} />Reroll</Button>}
        </div>
        {err && <p role="alert" className="text-sm text-danger">{err}</p>}
        {res && (
          <section aria-label="Proposal" className="space-y-2">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <b>{money(res.total)}</b> in <b>{res.picks.reduce((n, p) => n + p.quantity, 0)}</b> cop{res.picks.reduce((n, p) => n + p.quantity, 0) === 1 ? "y" : "ies"}
              <Badge tone={res.reached ? "ok" : "warn"}>{(res.ratio * 100).toFixed(0)} % of the price</Badge>
              <span className="text-xs text-muted">pool {res.pool_copies} copies in {res.pool} stacks</span>
            </div>
            {!res.reached && <p role="status" className="text-sm text-warn">{res.picks.length === 0 ? "Nothing in the pool fits this price." : `The pool cannot reach ${res.ratio_min} %: this is the best fit. Lower the price or add stock.`}</p>}
            {res.picks.length > 0 && (
              <ul className="divide-y divide-line rounded border border-line text-sm">
                {res.picks.map((p) => (
                  <li key={`${p.source}:${p.stack_id}`} className="flex items-center justify-between gap-2 px-2 py-1">
                    <span>{p.quantity} × {p.name} {p.source === "deck" && <span className="text-xs text-muted">deck card</span>}</span>
                    <span className="text-muted">{money(p.unit_value)} each · {money(p.unit_value * p.quantity)}</span>
                  </li>))}
              </ul>)}
            <div className="flex justify-end">
              <Button disabled={accept.isPending || res.picks.length === 0} onClick={() => accept.mutate()}>Accept: move these into the product</Button>
            </div>
          </section>)}
      </div>
    </Drawer>);
}
