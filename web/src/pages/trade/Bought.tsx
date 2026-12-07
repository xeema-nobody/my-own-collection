import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, money, type TradePurchaseRow } from "../../lib/api";
import { Badge, EmptyState, Input, Pagination, Select, Skeleton, Table, Td, Th, THead, Tr } from "../../components/ui";
import { QueryError } from "../../components/QueryState";
import { usePeriod } from "./period";

const KINDS = [{ value: "single", label: "Singles" }, { value: "slab", label: "Slabs" }, { value: "sealed", label: "Sealed" }, { value: "other", label: "Others" }];
const TYPES = [{ value: "purchased", label: "Purchased" }, { value: "traded", label: "Traded" }];
const STATUS = [{ value: "owned", label: "Owned" }, { value: "sold", label: "Sold" }, { value: "gifted", label: "Gifted" }, { value: "removed", label: "Removed" }];

function Row({ r, indent = false }: { r: TradePurchaseRow; indent?: boolean }) {
  return (
    <Tr>
      <Td>{r.date ?? "—"}</Td>
      <Td className={indent ? "pl-6" : undefined}><Link className="hover:underline" to={`/cards/${encodeURIComponent(r.card_id)}`}>{r.name}</Link>{r.set && <span className="text-muted"> · {r.set}</span>}</Td>
      <Td className="num text-right">{r.quantity}</Td>
      <Td className="num text-right">{money(r.unit_price, r.currency)}</Td>
      <Td className="num text-right">{money(r.total, r.currency)}</Td>
      <Td>{r.source ?? "—"}</Td>
      <Td>{r.type ?? "—"}</Td>
      <Td><Badge tone={r.status === "owned" ? "neutral" : r.status === "sold" ? "ok" : "warn"}>{r.status}</Badge></Td>
    </Tr>);
}

/** Trade > Bought: what I paid for, owned or gone. Bundle purchases are one line that opens its members. */
export default function Bought() {
  const { since, until, control } = usePeriod();
  const [kind, setKind] = useState(""); const [type, setType] = useState(""); const [status, setStatus] = useState("");
  const [source, setSource] = useState(""); const [q, setQ] = useState(""); const [page, setPage] = useState(1); const [size, setSize] = useState(50);
  const params = { kind, type, status, source, q, since, until, limit: size, offset: (page - 1) * size };
  const res = useQuery({ queryKey: ["trade", "purchases", params], queryFn: () => api.tradePurchases(params), placeholderData: keepPreviousData });
  const d = res.data;
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(1); };
  return (
    <div className="space-y-3">
      {control}
      <div className="flex flex-wrap items-center gap-2">
        <div className="w-36"><Select aria-label="Kind" value={kind} onChange={reset(setKind)} allLabel="All kinds" options={KINDS} /></div>
        <div className="w-36"><Select aria-label="Type" value={type} onChange={reset(setType)} allLabel="All types" options={TYPES} /></div>
        <div className="w-36"><Select aria-label="Status" value={status} onChange={reset(setStatus)} allLabel="Any status" options={STATUS} /></div>
        <Input aria-label="Source" placeholder="Where bought" className="w-40" value={source} onChange={(e) => reset(setSource)(e.target.value)} />
        <Input aria-label="Search bought" placeholder="Search name" className="w-44" value={q} onChange={(e) => reset(setQ)(e.target.value)} />
      </div>
      <QueryError q={res} label="Purchases" />
      {!d ? (res.isLoading && <Skeleton className="h-32" />) : d.items.length === 0 ? <EmptyState title="No purchases match">Cost comes from each stack's "Acquired" details and from bundle purchases.</EmptyState> : (<>
        <Table>
          <THead><Th>Date</Th><Th>Item</Th><Th className="text-right">Qty</Th><Th className="text-right">Unit</Th><Th className="text-right">Total</Th><Th>Where</Th><Th>Type</Th><Th>Status</Th></THead>
          <tbody>
            {d.items.map((l) => l.line === "bundle" ? (
              <Tr key={l.bundle_id}><Td colSpan={8}>
                <details><summary className="flex cursor-pointer flex-wrap items-baseline gap-x-4">
                  <span>{l.date ?? "—"}</span><span className="font-medium">Bundle of {l.members.length}</span><span className="text-muted">{l.quantity} cards{l.source ? ` · ${l.source}` : ""}</span>
                  <span className="num ml-auto">{money(l.total, l.currency)}</span></summary>
                  <Table><tbody>{l.members.map((m) => <Row key={m.id} r={m} indent />)}</tbody></Table>
                </details></Td></Tr>
            ) : <Row key={l.id} r={l as TradePurchaseRow} />)}
          </tbody>
          <tfoot><Tr><Td colSpan={2} className="font-medium">Total ({d.total_lines} line{d.total_lines === 1 ? "" : "s"})</Td><Td className="num text-right">{d.totals.quantity}</Td><Td /><Td className="num text-right font-medium">{money(d.totals.spent)}</Td><Td colSpan={3} className="text-muted">{Object.entries(d.totals.currency_other).map(([c, v]) => money(v, c)).join(", ")}</Td></Tr></tfoot>
        </Table>
        <Pagination page={page} pageSize={size} total={d.total_lines} onPage={setPage} onPageSize={(n) => { setSize(n); setPage(1); }} />
      </>)}
    </div>);
}
