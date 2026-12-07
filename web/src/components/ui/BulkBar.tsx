import type { ReactNode } from "react";
import { Button } from "./Button";

/** The bar over a list while rows are picked: "3 stacks selected", the bulk actions, Clear selection, then optional messages.
 *  The wording is the caller's (`one` / `many`: "stack" / "stacks", "entry" / "entries"). */
export function BulkBar({ count, one = "stack", many = "stacks", onClear, children, after }: {
  count: number; one?: string; many?: string; onClear: () => void; children?: ReactNode; after?: ReactNode;
}) {
  if (count <= 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg bg-surface-2 px-3 py-2 text-sm" role="status">
      <span>{count} {count === 1 ? one : many} selected</span>
      {children}
      <Button size="sm" variant="ghost" onClick={onClear}>Clear selection</Button>
      {after}
    </div>);
}
