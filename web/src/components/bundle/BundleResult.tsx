import type { ReactNode } from "react";

/** What the dialog shows after saving: one confirming sentence (`children` of the first line) and the member list below it. */
export function BundleResult({ message, extra, members }: { message: ReactNode; extra?: ReactNode; members: ReactNode }) {
  return <div className="space-y-2 text-sm" role="status">
    <p className="text-ok">{message}</p>
    {extra}
    <ul className="list-disc pl-5 text-muted">{members}</ul>
  </div>;
}
