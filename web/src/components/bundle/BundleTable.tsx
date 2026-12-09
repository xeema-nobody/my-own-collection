import type { ReactNode } from "react";
import { money, type BundlePreview, type BundlePreviewItem } from "../../lib/api";
import { Badge, Button, MoneyInput, Table, THead, Th } from "../ui";

export const SOURCE_LABEL: Record<string, string> = { listing: "Listed", value: "Our price", manual: "Typed", missing: "No price" };

/** Table shell of a bundle dialog; `heads` marks the right-aligned number columns. */
export function BundleTable({ heads, children }: { heads: { label: string; num?: boolean; className?: string }[]; children: ReactNode }) {
  return <Table><THead>{heads.map((h) => <Th key={h.label} num={h.num} className={h.className}>{h.label}</Th>)}</THead><tbody>{children}</tbody></Table>;
}

/** The weight input of one row with the badge that says where the weight comes from (listed, our price, typed, none). */
export function WeightInput({ label, width, value, placeholder, source, onChange }: {
  label: string; width: string; value: string; placeholder: string; source?: BundlePreviewItem["weight_source"]; onChange: (v: string) => void;
}) {
  return <div className="flex items-center justify-end gap-2">
    <div className={width}><MoneyInput aria-label={label} className="text-right" value={value} placeholder={source === "missing" ? placeholder : ""} onChange={onChange} /></div>
    {source && <span className="inline-block min-w-[4.5rem] whitespace-nowrap text-left"><Badge tone={source === "missing" ? "warn" : source === "manual" ? "accent" : "neutral"}>{SOURCE_LABEL[source]}</Badge></span>}
  </div>;
}

/** "discount 1.50 (10 %)": the gap between the reference total and the price actually paid (`word` differs: discount / saving). */
export function Adjustment({ p, plus, minus }: { p: BundlePreview; plus: string; minus: string }) {
  if (p.adjustment == null) return null;
  return <> · {p.adjustment >= 0 ? plus : minus} <span className="font-semibold">{money(Math.abs(p.adjustment))}</span>{p.adjustment_pct != null && ` (${Math.abs(p.adjustment_pct)} %)`}</>;
}

export const PreviewError = ({ error }: { error: unknown }) => error ? <p role="alert" className="text-danger">{(error as Error).message}</p> : null;

/** Modal footer: Close after saving, else the confirm button (label changes while saving), Cancel and the server error. */
export function BundleFooter({ done, can, pending, label, pendingLabel, error, onConfirm, onClose }: {
  done: boolean; can: boolean; pending: boolean; label: string; pendingLabel: string; error: unknown; onConfirm: () => void; onClose: () => void;
}) {
  if (done) return <Button onClick={onClose}>Close</Button>;
  return <div className="flex flex-wrap items-center gap-2">
    <Button disabled={!can} onClick={onConfirm}>{pending ? pendingLabel : label}</Button>
    <Button variant="secondary" onClick={onClose}>Cancel</Button>
    {!!error && <span role="alert" className="text-sm text-danger">{(error as Error).message}</span>}
  </div>;
}
