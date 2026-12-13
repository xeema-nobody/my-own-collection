import { Fragment, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { api, money, type LedgerLine } from "../../lib/api";
import { Badge, EmptyState, Input, Kpi, Pagination, Select, Skeleton, Table, Td, Th, THead, Tr } from "../../components/ui";
import { QueryError } from "../../components/QueryState";
import { usePeriod } from "./period";

const KINDS = [{ value: "opening", label: "Opened boxes" }, { value: "bundle", label: "Bundles" }, { value: "item", label: "Bought items" }];
const STATUS = [{ value: "open", label: "Not recovered yet" }, { value: "recovered", label: "Recovered" }];
const LABEL = { opening: "Opening", bundle: "Bundle", item: "Item" } as const;

const toneOf = (n: number | null) => (n == null ? undefined : n >= 0 ? "text-ok" : "text-danger");

/** How much of the cost came back: a bar plus the percentage (the bar stops at 100 %). */
export function Recovered({ l }: { l: Pick<LedgerLine, "recovered_pct" | "cost" | "currency"> }) {
  if (l.cost == null) return <span className="text-muted">cost unknown</span>;
  if (l.recovered_pct == null) return <span className="text-muted">{l.currency}: not compared</span>;
  const w = Math.max(0, Math.min(l.recovered_pct, 100));
  return (
    <span className="flex items-center gap-2">
      <span className="h-2 w-24 overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-label="Recovered" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(w)}>
        <span className="block h-full bg-ok" style={{ width: `${w}%` }} /></span>
      <span className="num text-xs">{l.recovered_pct}%</span>
    </span>);
}

function Copies({ l }: { l: LedgerLine }) {
  const c = l.copies;
  const held = c.held_own + c.held_selling + c.held_deck + c.held_mystery;
  const parts = [held && `${held} held`, c.sold && `${c.sold} sold`, c.given && `${c.given} given away`, c.other && `${c.other} not traced`].filter(Boolean);
  return <span className="text-muted">{parts.length ? parts.join(" · ") : "—"}</span>;
}

/** The members of one line: held copies (with their side), sold rows with their share, copies given away. */
function Detail({ line, id }: { line: string; id: string }) {
  const q = useQuery({ queryKey: ["trade", "ledger", "line", line, id], queryFn: () => api.ledgerLine(line, id) });
  const d = q.data;
  if (!d) return q.isLoading ? <Skeleton className="h-16" /> : <QueryError q={q} label="Ledger line" />;
  return (
    <div className="space-y-2 text-sm">
      {d.held.length > 0 && <div><div className="font-medium">Held now</div><ul>{d.held.map((h) => (
        <li key={`${h.source}${h.stack_id}`} className="flex justify-between gap-3">
          <span><Link className="hover:underline" to={`/cards/${encodeURIComponent(h.card_id)}`}>{h.name}</Link> <span className="text-muted">×{h.quantity} · {h.source === "deck" ? "deck cards" : h.source === "mystery" ? "in a mystery product" : h.ownership}</span></span>
          <span className="num">{h.value == null ? "not priced" : money(h.value)}</span></li>))}</ul></div>}
      {d.sold.length > 0 && <div><div className="font-medium">Sold</div><ul>{d.sold.map((s) => (
        <li key={s.exit_id} className="flex justify-between gap-3">
          <span>{s.name} <span className="text-muted">×{s.quantity}{s.platform ? ` · ${s.platform}` : ""}{s.date ? ` · ${s.date}` : ""}</span></span>
          <span className="num">{s.net == null ? "—" : money(s.net, s.currency)}</span></li>))}</ul></div>}
      {d.given.length > 0 && <div><div className="font-medium">Given away <span className="font-normal text-muted">(nothing came back)</span></div><ul>{d.given.map((g) => (
        <li key={g.exit_id}>{g.name} <span className="text-muted">×{g.quantity} · {g.reason}{g.date ? ` · ${g.date}` : ""}</span></li>))}</ul></div>}
      {d.held.length + d.sold.length + d.given.length === 0 && <p className="text-muted">No copies are linked to this line.</p>}
    </div>);
}

/** Trade > Ledger: for every opened box, bundle and bought item, what it cost, what is held now and what really came back. */
export default function Ledger() {
  const { since, until, control } = usePeriod();
  const [sp] = useSearchParams();
  const [kind, setKind] = useState(sp.get("kind") ?? ""); const [status, setStatus] = useState(""); const [q, setQ] = useState("");
  const [page, setPage] = useState(1); const [size, setSize] = useState(25);
  const [open, setOpen] = useState<string | null>(sp.get("line"));
  const params = { kind, status, q, since, until, limit: size, offset: (page - 1) * size };
  const res = useQuery({ queryKey: ["trade", "ledger", params], queryFn: () => api.ledger(params), placeholderData: keepPreviousData });
  const d = res.data;
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1); };
  const t = d?.totals;
  return (
    <div className="space-y-3">
      {control}
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-40"><Select aria-label="Kind" value={kind} onChange={reset(setKind)} allLabel="All lines" options={KINDS} /></div>
        <div className="w-44"><Select aria-label="Status" value={status} onChange={reset(setStatus)} allLabel="Any status" options={STATUS} /></div>
        <Input aria-label="Search ledger" placeholder="Search name" className="w-44" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
      </div>
      <QueryError q={res} label="Ledger" />
      {t && <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <Kpi label="Invested" value={money(t.cost)} hint={t.cost_unknown ? `${t.cost_unknown} line${t.cost_unknown === 1 ? "" : "s"} without a cost left out` : "cost of these lines"} />
        <Kpi label="Received back" value={money(t.received)} hint="sold, after fees and shipping" />
        <Kpi label="Held value" value={money(t.held_value)} hint={t.unpriced ? `${t.unpriced} copies not priced, not counted` : "market value of what is left"} />
        <Kpi label="Result" value={money(t.result)} tone={t.result >= 0 ? "ok" : "danger"} hint="received + held − invested" />
        <Kpi label="Not recovered yet" value={t.not_recovered} hint={t.listed ? `${t.listed} copies are published` : "lines still below their cost"} />
      </div>}
      {t && Object.keys(t.currency_other).length > 0 && <p className="text-xs text-muted">Not converted: {Object.entries(t.currency_other).map(([c, v]) => money(v, c)).join(", ")}</p>}
      {!d ? (res.isLoading && <Skeleton className="h-32" />) : d.items.length === 0 ? (
        <EmptyState title="No investments match">Open a sealed product, buy a bundle or give a stack a purchase cost: each one gets a line here. Cards added by hand have no cost, so they have no line.</EmptyState>
      ) : (<>
        <Table>
          <THead><Th>Date</Th><Th>What</Th><Th num>Cost</Th><Th>Copies</Th><Th num>Held value</Th><Th num>Received</Th><Th>Recovered</Th><Th num>Result</Th></THead>
          <tbody>
            {d.items.map((l) => {
              const key = `${l.line}:${l.id}`;
              return (
                <Fragment key={key}>
                  <Tr>
                    <Td>{l.date ?? "—"}</Td>
                    <Td><button type="button" className="text-left hover:underline" aria-expanded={open === key} onClick={() => setOpen(open === key ? null : key)}>{l.label}{l.units > 1 && l.line === "opening" ? ` ×${l.units}` : ""}</button>{" "}
                      <Badge tone={l.line === "opening" ? "accent" : l.line === "bundle" ? "warn" : "neutral"}>{LABEL[l.line]}</Badge></Td>
                    <Td num>{l.cost == null ? "unknown" : money(l.cost, l.currency)}</Td>
                    <Td><Copies l={l} /></Td>
                    <Td num>{money(l.held_value)}{l.unpriced > 0 && <span className="text-muted"> +{l.unpriced} unpriced</span>}</Td>
                    <Td num>{money(l.received)}</Td>
                    <Td><Recovered l={l} /></Td>
                    <Td num className={toneOf(l.result)}>{l.result == null ? "—" : money(l.result)}</Td>
                  </Tr>
                  {open === key && <Tr><Td colSpan={8}><Detail line={l.line} id={l.id} /></Td></Tr>}
                </Fragment>);
            })}
          </tbody>
        </Table>
        <Pagination page={page} pageSize={size} total={d.total_lines} onPage={setPage} onPageSize={(n) => { setSize(n); setPage(1); }} />
      </>)}
    </div>);
}
