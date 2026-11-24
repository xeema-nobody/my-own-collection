import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, money } from "../../lib/api";
import MysteryProduct from "./MysteryProduct";
import MysteryProposer from "./MysteryProposer";
import { Badge, Button } from "../ui";

/** Mystery boosters / boxes on the Others page (Step 10E). */
export default function MysteryPanel() {
  const list = useQuery({ queryKey: ["mystery", "list"], queryFn: api.mysteryList });
  const [proposing, setProposing] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const rows = (list.data ?? []).filter((p) => p.state !== "sold");
  return (
    <section aria-label="Mystery products" className="space-y-2 rounded border border-line p-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">Mystery products</h2>
        <Button size="sm" variant="secondary" onClick={() => setProposing(true)}>New mystery product</Button>
      </div>
      {rows.length === 0
        ? <p className="text-sm text-muted">None yet. A mystery booster or box moves random Selling items into one listing.</p>
        : <ul className="divide-y divide-line text-sm">{rows.map((p) => (
          <li key={p.id} className="flex items-center justify-between gap-2 py-1">
            <button type="button" className="text-left text-accent hover:underline" onClick={() => setOpen(p.id)}>{p.title}</button>
            <span className="flex items-center gap-2 text-muted">{p.copies} items · asking {money(p.price)} · contents {money(p.contents_value)}
              <Badge tone={p.state === "listed" ? "ok" : p.state === "queued" ? "accent" : "neutral"}>{p.state}</Badge></span>
          </li>))}</ul>}
      <MysteryProposer open={proposing} onClose={() => setProposing(false)} onCreated={setOpen} />
      <MysteryProduct id={open} onClose={() => setOpen(null)} />
    </section>);
}
