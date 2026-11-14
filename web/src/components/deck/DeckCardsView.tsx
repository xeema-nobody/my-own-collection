import type { DeckProposal } from "../../lib/api";

const SECTIONS = ["Pokémon", "Trainer"] as const;

function Tile({ name, image, n }: { name: string; image: string | null; n?: number }) {
  return (
    <div className="relative shrink-0">
      {image ? <img src={image} alt={name} className="h-28 rounded" /> :
        <span className="flex h-28 w-20 items-center justify-center rounded border border-line bg-surface p-1 text-center text-xs">{name}</span>}
      {n != null && n > 1 && <span className="num absolute right-1 top-1 rounded-sm bg-black px-1.5 py-0.5 text-xs font-bold leading-none text-white shadow">×{n}</span>}
    </div>);
}

/** Every card of a candidate in one view: Pokémon, then Trainer, then Energy (one tile per distinct card with its count). */
export default function DeckCardsView({ p, index, energyImages }: { p: DeckProposal; index: number; energyImages?: Record<string, string | null> }) {
  const energy = Object.entries(p.energy).filter(([, n]) => n > 0);
  const sum = (xs: { quantity: number }[]) => xs.reduce((a, c) => a + c.quantity, 0);
  return (
    <div aria-label={`All cards ${index + 1}`} className="space-y-3 rounded border border-line p-2">
      {SECTIONS.map((s) => {
        const cs = p.cards.filter((c) => (s === "Pokémon" ? c.supertype === "Pokémon" : c.supertype !== "Pokémon" && c.supertype !== "Energy"));
        return cs.length > 0 && (
          <section key={s}><h4 className="mb-1 text-xs font-medium text-muted">{s} ({sum(cs)})</h4>
            <div className="flex flex-wrap gap-1.5">{cs.map((c) => <Tile key={c.stack_id} name={c.name} image={c.image} n={c.quantity} />)}</div></section>);
      })}
      {energy.length > 0 && (
        <section><h4 className="mb-1 text-xs font-medium text-muted">Energy ({energy.reduce((a, [, n]) => a + n, 0)})</h4>
          <div className="flex flex-wrap gap-1.5">{energy.map(([t, n]) => <Tile key={t} name={`${t} Energy`} image={energyImages?.[t] ?? null} n={n} />)}</div></section>)}
    </div>);
}
