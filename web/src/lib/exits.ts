import type { BundleRecord, CollectionExit } from "./api";

export type ExitLine = { kind: "exit"; exit: CollectionExit } | { kind: "bundle"; id: string; rows: CollectionExit[]; record?: BundleRecord };

/** Exit rows (newest first) with the rows of one bundle sale folded into a single line at the place of its first row. */
export function groupExits(rows: CollectionExit[], bundles: BundleRecord[] = []): ExitLine[] {
  const rec = new Map(bundles.map((b) => [b.id, b]));
  const byBundle = new Map<string, CollectionExit[]>();
  for (const r of rows) if (r.bundle_id) byBundle.set(r.bundle_id, [...(byBundle.get(r.bundle_id) ?? []), r]);
  const out: ExitLine[] = [];
  const seen = new Set<string>();
  for (const r of rows) {
    if (!r.bundle_id) { out.push({ kind: "exit", exit: r }); continue; }
    if (seen.has(r.bundle_id)) continue;
    seen.add(r.bundle_id);
    out.push({ kind: "bundle", id: r.bundle_id, rows: byBundle.get(r.bundle_id)!, record: rec.get(r.bundle_id) });
  }
  return out;
}

/** Money of an exit row: the exact row total when there is one, else price x quantity. */
export const exitTotal = (x: CollectionExit): number | null => x.total ?? (x.price != null ? x.price * x.quantity : null);
