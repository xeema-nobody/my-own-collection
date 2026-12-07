import type { ReactNode } from "react";

/** The bordered inline form of a one-step action (move, remove, open): heading line, content, `onSubmit` without a page reload.
 *  `compact` = the tighter variant of the move forms (text-sm, space-y-2); the default is the roomier remove / open form. */
export function InlineAction({ label, title, onSubmit, compact, children }: { label: string; title: ReactNode; onSubmit: () => void; compact?: boolean; children: ReactNode }) {
  return (
    <form className={`rounded border border-line p-3 ${compact ? "space-y-2 text-sm" : "space-y-3"}`} aria-label={label} onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
      <div className={compact ? "font-medium" : "text-sm font-medium"}>{title}</div>
      {children}
    </form>);
}

/** The red line under an action's content when its call failed (nothing for no error). */
export const ActionError = ({ error, compact }: { error: unknown; compact?: boolean }) =>
  error ? <p role="alert" className={compact ? "text-danger" : "text-sm text-danger"}>{typeof error === "string" ? error : (error as Error).message}</p> : null;
