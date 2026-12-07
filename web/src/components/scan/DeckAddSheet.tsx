import { useState } from "react";
import { money, type ScanCard } from "../../lib/api";
import { LANGUAGES, loadDeckCopies } from "../../lib/scan";
import { OwnershipPick } from "../OwnershipControl";
import { variantLabel } from "../../lib/variants";
import { useOwnership, type Ownership } from "../../lib/ownership";
import { Badge, Button, Field, Select, Stepper } from "../ui";

export type DeckAddBody = { card_id: string; variant: string | null; language: string; quantity: number; ownership?: Ownership };

/** Deck cards mode: the picked print, a copies stepper (remembered between cards) and one Add. No condition or cost. */
export default function DeckAddSheet({ card, language, busy, error, onBack, onAdd }: {
  card: ScanCard; language: string; busy?: boolean; error?: string | null; onBack: () => void; onAdd: (body: DeckAddBody) => void;
}) {
  const [qty, setQty] = useState(loadDeckCopies);
  const [lang, setLang] = useState(language);
  const [ownership, setOwnership] = useOwnership();
  const [variant, setVariant] = useState<string | null>(card.variants[0] ?? null);
  return (
    <div className="space-y-4">
      <div className="flex gap-3">
        {card.image && <img src={card.image} alt="" className="w-24 rounded" />}
        <div className="space-y-1 text-sm">
          <div className="text-base font-semibold">{card.name}</div>
          <div className="text-muted">{card.set.name}{card.year ? ` · ${card.year}` : ""} · #{card.number}{card.printed_total ? `/${card.printed_total}` : ""}</div>
          {card.rarity && <Badge>{card.rarity}</Badge>}
          <div className="num font-semibold">{money(card.price)}</div>
          <Button variant="ghost" size="sm" onClick={onBack}>Pick another version</Button>
        </div>
      </div>
      {card.variants.length > 1 && <Field label="Which print">
        <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Which print">
          {card.variants.map((v) => <Button key={v} variant={v === variant ? "primary" : "secondary"} role="radio" aria-checked={v === variant} onClick={() => setVariant(v)}>{variantLabel(v)}</Button>)}
        </div></Field>}
      <OwnershipPick value={ownership} onChange={setOwnership} />
      <div className="flex items-end gap-4">
        <Field label="Language"><Select aria-label="Language" value={lang} onChange={setLang} options={LANGUAGES.map(([value, label]) => ({ value, label }))} /></Field>
        <Field label="Copies"><Stepper label="copies" value={qty} min={1} max={99} onChange={setQty} /></Field>
      </div>
      <p className="text-xs text-muted">For your Deck cards: not part of the collection value. Copies and Own / Selling are remembered for the next card.</p>
      {error && <p role="alert" className="rounded bg-danger/15 px-3 py-2 text-sm text-danger">{error}</p>}
      <Button className="w-full py-3 text-base" disabled={busy} onClick={() => onAdd({ card_id: card.id, variant, language: lang, quantity: qty, ownership })}>
        {busy ? "Adding…" : `Add ${qty} to Deck cards`}</Button>
    </div>);
}
