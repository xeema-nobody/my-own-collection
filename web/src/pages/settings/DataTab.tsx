import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { api, money, type BundleRecord, type CollectionExit } from "../../lib/api";
import { exitDetail, exitNet, exitTotal, groupExits } from "../../lib/exits";
import { exitLabel } from "../../components/collection/RemoveStack";
import { errorText } from "../../components/QueryState";
import PublishQueueView from "../../components/collection/PublishQueue";
import { Button, FileDrop, SegmentedControl, Section } from "../../components/ui";

const MODE_HINT = { set: "Sets each stack's quantity to the file value. Re-importing the same file changes nothing.", add: "Adds the file quantity to what you already own." };

function PhotosSection() {
  const q = useQuery({ queryKey: ["photos", "stats"], queryFn: api.photoStats });
  if (!q.data) return null;
  return (
    <Section title="Photos">
      <p className="text-sm"><span className="num font-semibold">{q.data.count}</span> photo{q.data.count === 1 ? "" : "s"} · <span className="num font-semibold">{(q.data.bytes / 1e6).toFixed(1)} MB</span> in the database.
        <span className="text-muted"> Each daily backup holds a full copy; <code>scripts/backup.sh --no-photos</code> leaves them out.</span></p>
    </Section>);
}

function SalesSection() {
  const q = useQuery({ queryKey: ["sales", "report"], queryFn: api.salesReport });
  const r = q.data;
  if (!r) return null;
  const n = (s: string) => r.by_status[s]?.stacks ?? 0;
  const sold = r.sold;
  return (
    <Section title="Sales">
      <div className="grid grid-cols-2 gap-x-6 gap-y-1 text-sm sm:grid-cols-4">
        <div>Published <span className="num font-semibold">{n("listed")}</span> <span className="num text-muted">{money(r.listed_value)}</span></div>
        <div>Sold <span className="num font-semibold">{sold.sales}</span> <span className="num text-muted">{money(sold.revenue)}</span>{(sold.bundles ?? 0) > 0 && <span className="text-muted"> (incl. {sold.bundles} bundle{sold.bundles === 1 ? "" : "s"})</span>}</div>
        {sold.net != null && <div>Received <span className="num font-semibold">{money(sold.net)}</span></div>}
        <div>Fees + shipping <span className="num font-semibold">{money(sold.fees + sold.shipping)}</span></div>
        <div>Realised profit <span className="num font-semibold">{sold.realised == null ? "—" : money(sold.realised)}</span>
          {sold.realised != null && sold.realised_known < sold.sales && <span className="text-muted"> ({sold.realised_known}/{sold.sales} with cost)</span>}</div>
        <div>Avg days to sell <span className="num font-semibold">{sold.avg_days_to_sell ?? "—"}</span></div>
      </div>
      {Object.keys(r.platforms).length > 0 && <ul className="mt-2 text-sm text-muted">
        {Object.entries(r.platforms).map(([p, v]) => <li key={p} className="num">{p}: {v.stacks} stack{v.stacks === 1 ? "" : "s"} · {money(v.value)}</li>)}</ul>}
    </Section>);
}

function ExitsSection() {
  const q = useQuery({ queryKey: ["exits"], queryFn: api.collectionExits });
  const b = useQuery({ queryKey: ["bundles", "sale"], queryFn: () => api.bundles("sale") });
  const lines = groupExits(q.data ?? [], b.data ?? []);
  return (
    <Section title="Sold, gifted and removed">
      {lines.length === 0 ? <p className="text-sm text-muted">Nothing yet. Use "Sell / remove" in a stack's details.</p> : (
        <ul className="divide-y divide-line text-sm">
          {lines.slice(0, 30).map((l) => l.kind === "exit" ? (
            <li key={l.exit.id} className="flex items-baseline justify-between gap-3 py-1.5">
              <span>{l.exit.card?.name ?? l.exit.card_id} <span className="text-muted">{l.exit.card?.set} · ×{l.exit.quantity}{l.exit.note ? ` · ${l.exit.note}` : ""}{exitDetail(l.exit) ? ` · ${exitDetail(l.exit)}` : ""}</span></span>
              <span className="num shrink-0 text-muted">{exitLabel(l.exit.reason)}{l.exit.price != null ? ` ${money(l.exit.price, l.exit.currency)}/ea` : ""}{l.exit.platform ? ` · ${l.exit.platform}` : ""}{l.exit.realised != null ? ` · realised ${money(l.exit.realised, l.exit.currency)}` : ""} · {l.exit.date}</span>
            </li>) : <BundleLine key={l.id} rows={l.rows} record={l.record} />)}
        </ul>)}
    </Section>);
}

/** One bundle sale: a summary line that opens the members with their final price and realised. */
function BundleLine({ rows, record }: { rows: CollectionExit[]; record?: BundleRecord }) {
  const cur = rows[0].currency;
  const total = record?.total ?? rows.reduce((a, x) => a + (exitTotal(x) ?? 0), 0);
  const cards = rows.reduce((a, x) => a + x.quantity, 0);
  const known = rows.filter((x) => x.realised != null);
  const discount = record?.adjustment;
  const nets = rows.map(exitNet);
  const received = record?.net ?? (nets.every((n) => n != null) ? nets.reduce((a: number, n) => a + (n ?? 0), 0) : null);
  return (
    <li className="py-1.5">
      <details>
        <summary className="flex cursor-pointer items-baseline justify-between gap-3">
          <span><span className="font-medium">Bundle of {rows.length}</span> <span className="text-muted">{cards} card{cards === 1 ? "" : "s"}{record?.note ? ` · ${record.note}` : ""}</span></span>
          <span className="num shrink-0 text-muted">Sold {money(total, cur)}{discount != null && discount !== 0 ? ` · ${discount > 0 ? "discount" : "premium"} ${money(Math.abs(discount), cur)}` : ""}{received != null ? ` · received ${money(received, cur)}` : ""}{rows[0].platform ? ` · ${rows[0].platform}` : ""}{known.length ? ` · realised ${money(known.reduce((a, x) => a + (x.realised ?? 0), 0), cur)}` : ""} · {rows[0].date}</span>
        </summary>
        <ul className="mt-1 space-y-0.5 pl-4 text-muted">
          {rows.map((x) => <li key={x.id} className="flex justify-between gap-3"><span>{x.card?.name ?? x.card_id} ×{x.quantity}{exitDetail(x) ? ` · ${exitDetail(x)}` : ""}</span>
            <span className="num">{money(exitTotal(x), x.currency)}{x.realised != null ? ` · realised ${money(x.realised, x.currency)}` : ""}</span></li>)}
        </ul>
      </details>
    </li>);
}

export default function DataTab() {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState<"set" | "add">("set");
  const xfer = useMutation({
    mutationFn: () => api.importCollection(file!, file!.name.toLowerCase().endsWith(".csv") ? "csv" : "json", mode),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["collection"] }),
  });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Section title="Export collection">
        <p className="mb-3 text-sm text-muted">Download every stack with quantity, condition, grading, cost and how it was acquired. Prices are not included.</p>
        <div className="flex gap-2">
          <a className="inline-flex items-center gap-1.5 rounded border border-line bg-surface px-3 py-1.5 text-sm font-medium hover:bg-surface-2" href={api.exportCollectionUrl("json")}><Download size={14} aria-hidden />Export JSON</a>
          <a className="inline-flex items-center gap-1.5 rounded border border-line bg-surface px-3 py-1.5 text-sm font-medium hover:bg-surface-2" href={api.exportCollectionUrl("csv")}><Download size={14} aria-hidden />Export CSV</a>
        </div>
        <p className="mt-3 text-xs text-muted">Full database backups: <code>scripts/backup.sh</code> (see docs/backup.md).</p>
      </Section>
      <Section title="Import collection">
        <FileDrop file={file} accept=".json,.csv" hint="Drop a .json or .csv file here, or click to choose" onFile={(f) => { setFile(f); xfer.reset(); }} />
        <div className="mt-3">
          <SegmentedControl label="Import mode" value={mode} onChange={setMode} options={[{ value: "set", label: "Set quantities" }, { value: "add", label: "Add to quantities" }]} />
          <p className="mt-1 text-xs text-muted">{MODE_HINT[mode]}</p>
        </div>
        <Button className="mt-3" disabled={!file || xfer.isPending} onClick={() => xfer.mutate()}>Import</Button>
        {xfer.data && (
          <div className="mt-3 rounded-lg bg-surface-2 p-3 text-sm">
            <p>Created {xfer.data.created}, updated {xfer.data.updated}, {xfer.data.errors.length} rejected.</p>
            {xfer.data.errors.length > 0 && <ul className="mt-1 text-xs text-danger">{xfer.data.errors.slice(0, 10).map((e) => <li key={e.row}>row {e.row}: {e.error}</li>)}</ul>}
          </div>)}
        {xfer.error && <p className="mt-3 text-sm text-danger">{errorText(xfer.error)}</p>}
      </Section>
      <div className="lg:col-span-2"><PhotosSection /></div>
      <div className="lg:col-span-2"><Section title="Vinted publish queue"><PublishQueueView /></Section></div>
      <div className="lg:col-span-2"><SalesSection /></div>
      <div className="lg:col-span-2"><ExitsSection /></div>
    </div>);
}
