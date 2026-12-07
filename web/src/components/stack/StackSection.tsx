import type { ReactNode } from "react";

/** One block of the stack drawer: a rule above, an aria name and the same spacing everywhere (Cost, Places, Price, Photos, Sale...). */
export function StackSection({ label, title, gap = 1, small = true, children }: { label: string; title?: ReactNode; gap?: 1 | 2; small?: boolean; children: ReactNode }) {
  return (
    <section className={`${gap === 2 ? "space-y-2" : "space-y-1"} border-t border-line pt-3${small ? " text-sm" : ""}`} aria-label={label}>
      {title && <h3 className="font-medium">{title}</h3>}
      {children}
    </section>);
}
