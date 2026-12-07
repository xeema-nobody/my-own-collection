import { money } from "../../lib/api";

/** The strip under the filters: how many stacks match and what they are worth, or (no filter) the grading potential of the list. */
export default function FilteredTotals({ t, dirty, showGrading }: { t: any; dirty: boolean; showGrading: boolean }) {
  return (<>
    {dirty && t && <div className="flex flex-wrap items-center gap-x-5 gap-y-1 rounded-lg bg-surface-2 px-3 py-2 text-sm" role="status" aria-label="Filtered totals">
        <span className="font-medium">{t.stacks} stack{t.stacks === 1 ? "" : "s"} match</span>
        <span className="num text-muted">{t.cards} cards</span>
        <span className="num">Value <span className="font-semibold">{money(t.value)}</span></span>
        <span className="num">Cost <span className="font-semibold">{money(t.cost)}</span>{t.cost_missing > 0 && <span className="text-muted"> ({t.cost_missing} without)</span>}</span>
        {(t.listed_stacks ?? 0) > 0 && <span className="num">Listed <span className="font-semibold">{money(t.listed_value)}</span> ({t.listed_stacks})</span>}
        <span className={`num ${t.pl == null ? "text-muted" : t.pl >= 0 ? "text-ok" : "text-danger"}`}>P/L <span className="font-semibold">{t.pl == null ? "—" : money(t.pl)}</span></span>
        {showGrading && t.grading_potential != null && <span className="num" title="Sum of the positive net at grade 9 over these stacks, times copies">Grading potential <span className="font-semibold text-accent">{money(t.grading_potential)}</span>{(t.worth_stacks ?? 0) > 0 && <span className="text-muted"> ({t.worth_stacks} worth grading)</span>}</span>}
      </div>}
    {!dirty && showGrading && t?.grading_potential != null && <div className="text-sm" role="status" aria-label="Grading potential">
        <span className="num" title="Sum of the positive net at grade 9 over these stacks, times copies">Grading potential <span className="font-semibold text-accent">{money(t.grading_potential)}</span>{(t.worth_stacks ?? 0) > 0 && <span className="text-muted"> ({t.worth_stacks} worth grading)</span>}</span></div>}
  </>);
}
