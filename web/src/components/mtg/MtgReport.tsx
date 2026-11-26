import { money, type MtgMsg, type MtgReport as Report } from "../../lib/api";
import { Badge } from "../ui";

function List({ title, items, tone }: { title: string; items: MtgMsg[]; tone: string }) {
  if (!items.length) return null;
  return <div><div className={`text-xs font-medium ${tone}`}>{title} ({items.length})</div>
    <ul className="mt-1 list-disc space-y-0.5 pl-5">{items.map((m, n) => <li key={n}>{m.text}</li>)}</ul></div>;
}

function Bars({ label, rows }: { label: string; rows: { key: string; n: number }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.n));
  return (
    <div aria-label={label}><div className="mb-1 text-xs font-medium text-muted">{label}</div>
      <ul className="space-y-0.5">{rows.map((r) => (
        <li key={r.key} className="flex items-center gap-2 text-xs"><span className="w-6 text-muted">{r.key}</span>
          <span className="h-2 rounded bg-accent" style={{ width: `${(r.n / max) * 100}%`, minWidth: r.n ? 2 : 0 }} /><span className="num">{r.n}</span></li>))}</ul>
    </div>);
}

/** Live Commander report (offline rules, docs/mtg-deck-rules.md): verdict, counts, role targets, curve and pip bars. */
export default function MtgReport({ report, estimate }: { report: Report; estimate?: { value: number | null; unpriced: number } }) {
  const c = report.counts;
  return (
    <div className="space-y-3 text-sm" aria-label="Deck report">
      <div className="flex flex-wrap items-center gap-2"><Badge tone={report.ready ? "ok" : "warn"}>{report.ready ? "Ready" : "Not ready"}</Badge><span>{report.verdict}</span></div>
      <div className="num text-muted">{c.total} / 100 · {c.lands} lands ({c.basic} basic, {c.virtual} free fill) · identity {report.identity.join("") || "colourless"}</div>
      {estimate && <div>Value {estimate.value == null ? <span className="text-muted">no price</span> : <b>{money(estimate.value)}</b>}
        {estimate.unpriced > 0 && <span className="text-muted"> · {estimate.unpriced} unpriced</span>}</div>}
      <List title="Errors" items={report.errors} tone="text-danger" />
      <List title="Warnings" items={report.warnings} tone="text-accent" />
      <List title="Info" items={report.info} tone="text-muted" />
      <div aria-label="Role targets"><div className="mb-1 text-xs font-medium text-muted">Roles (soft targets)</div>
        <div className="flex flex-wrap gap-1.5">{report.targets.map((t) => (
          <Badge key={t.role} tone={t.have >= (t.min ?? t.target) ? "ok" : "neutral"}>{t.role} {t.have} / {t.target}</Badge>))}</div></div>
      <Bars label="Mana curve" rows={report.curve.map((n, i) => ({ key: i === 7 ? "7+" : String(i), n }))} />
      {Object.keys(report.pips).length > 0 && <Bars label="Colour pips" rows={Object.entries(report.pips).map(([key, n]) => ({ key, n }))} />}
    </div>);
}
