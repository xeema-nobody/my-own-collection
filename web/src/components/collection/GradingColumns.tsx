import { money, type GradeCell, type GradeUpside, type GradingDefaults } from "../../lib/api";
import { GRADERS } from "../../lib/collectionList";
import { Checkbox, Input, Select } from "../ui";
import { whyEstimated } from "./parts";

export const GRADE_KEYS = ["8", "9", "10"] as const;

/** `+€12.30` / `-€8.00` (cents), "—" when unknown. */
export const signedMoney = (c: number | null | undefined) =>
  c == null ? "—" : `${c > 0 ? "+" : c < 0 ? "-" : ""}${money(Math.abs(c))}`;

const netTone = (n: number | null | undefined) => n != null && n > 0 ? "text-accent" : "text-muted";

const tip = (c: GradeCell) => [c.price_kind, c.source, c.sample_size ? `${c.sample_size} sale${c.sample_size === 1 ? "" : "s"}` : null,
  c.thin ? "thin: few sales" : null].filter(Boolean).join(" · ");

/** One grade of one stack: graded price of a copy, with the net after raw price and fee underneath. */
export function GradeCellView({ cell }: { cell: GradeCell | null | undefined }) {
  if (!cell) return <span className="text-muted" title="No graded price">—</span>;
  return <div title={tip(cell)}>
    <span className="inline-flex items-center justify-end gap-1">
      {cell.estimated && <span className="text-warn" title="Estimated: another grade or company-agnostic price">≈</span>}
      <span className="font-semibold">{money(cell.value)}</span>
      {cell.thin && <span className="text-xs text-muted">thin</span>}</span>
    <div className={`text-xs ${netTone(cell.net)}`}>{signedMoney(cell.net)}</div></div>;
}

export function BestNet({ u }: { u: GradeUpside | null | undefined }) {
  return <span className={netTone(u?.best_net)}>{signedMoney(u?.best_net)}</span>;
}

/** Grader picker (PSA by default) for the grading columns; sits next to the search box. */
export function GraderSelect({ company, onCompany }: { company: string; onCompany: (v: string) => void }) {
  return <div className="flex items-center gap-2"><span className="text-xs text-muted">Graded at</span>
    <div className="w-24"><Select aria-label="Grader" value={company} onChange={onCompany} options={GRADERS.map((g) => ({ value: g, label: g }))} /></div></div>;
}

/** Grading options inside the filters panel: cost per card, "Worth grading" filter, plain-words caveats. */
export function GradingOptions({ fee, onFee, defaults, worth, onWorth }: {
  fee: string; onFee: (v: string) => void; defaults?: GradingDefaults; worth: boolean; onWorth: (v: boolean) => void;
}) {
  return (
    <div className="space-y-1" role="group" aria-label="Grading">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="w-44"><Input aria-label="Grading cost per card (€)" type="number" min="0" step="0.01" inputMode="decimal"
          placeholder={defaults ? `Grading cost € (${(defaults.fee / 100).toFixed(2)})` : "Grading cost €"} value={fee} onChange={(e) => onFee(e.target.value)} /></div>
        <Checkbox label="Worth grading" checked={worth} onChange={(e) => onWorth(e.target.checked)} />
        {defaults && <span className="text-xs text-muted">= net at grade 9 of at least {money(defaults.min_net)}</span>}
      </div>
      <p className="text-xs text-muted">Net = graded price − raw price of one copy − grading cost, assuming the card comes back at that grade (most raw near-mint cards grade 8-9, not 10).
        Shipping, insurance and waiting are not modelled. ≈ = estimate, thin = few sales, — = no graded price fetched yet.</p>
    </div>);
}

/** Drawer section: the three graded prices, the raw price and the cost used, each with its why-estimated text. */
export function GradingLines({ u }: { u: GradeUpside }) {
  const none = GRADE_KEYS.every((g) => !u.grades[g]);
  return (
    <section className="space-y-1 border-t border-line pt-3 text-sm" aria-label="Grading upside">
      <h3 className="font-medium">If graded ({u.company})</h3>
      <div className="num text-muted">Raw copy {money(u.raw_unit)} · grading cost {money(u.fee)}</div>
      {GRADE_KEYS.map((g) => {
        const c = u.grades[g];
        const why = c ? whyEstimated({ ...c, grading: { company: u.company, grade: Number(g) } }) : "";
        return <div key={g} className="flex flex-wrap items-baseline gap-x-2">
          <span className="w-14 text-muted">{u.company} {g}</span>
          {c ? <><span className="num font-semibold">{money(c.value)}</span>
            <span className={`num ${netTone(c.net)}`}>{signedMoney(c.net)}</span>
            {why && <span className="text-xs text-warn">≈ {why}</span>}
            {c.thin && <span className="text-xs text-muted">thin{c.sample_size ? `: ${c.sample_size} sold` : ""}</span>}</>
            : <span className="text-muted">no graded price</span>}</div>;
      })}
      {none && <p className="text-xs text-muted">No graded price yet: use "Fetch prices for this stack" above.</p>}
    </section>);
}
