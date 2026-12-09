import * as RD from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";

/** Right-side panel for row details (Radix Dialog: focus trap, Esc to close). */
export function Drawer({ open, onClose, title, children }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode }) {
  return (
    <RD.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <RD.Portal>
        <RD.Overlay className="fixed inset-0 z-40 bg-black/50" />
        <RD.Content aria-describedby={undefined} className="fixed inset-y-0 right-0 z-50 w-full max-w-2xl overflow-y-auto bg-bg p-5 shadow-lg">
          <div className="mb-4 flex items-start justify-between gap-3">
            <RD.Title className="text-lg font-semibold">{title}</RD.Title>
            <RD.Close aria-label="Close" className="rounded p-1 text-muted hover:bg-surface-2 hover:text-fg"><X size={18} /></RD.Close>
          </div>
          {children}
        </RD.Content>
      </RD.Portal>
    </RD.Root>);
}

/** Large centered dialog: fixed header + footer, only `children` scrolls (Radix Dialog: focus trap, Esc to close). */
export function Modal({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  return (
    <RD.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <RD.Portal>
        <RD.Overlay className="fixed inset-0 z-40 bg-black/60" />
        <RD.Content aria-describedby={undefined} className={`fixed left-1/2 top-1/2 z-50 flex h-[92vh] w-[96vw] ${wide ? "max-w-[96rem]" : "max-w-6xl"} -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-lg border border-line bg-bg shadow-lg`}>
          <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-3">
            <RD.Title className="text-lg font-semibold">{title}</RD.Title>
            <RD.Close aria-label="Close" className="rounded p-1 text-muted hover:bg-surface-2 hover:text-fg"><X size={18} /></RD.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-5">{children}</div>
          {footer && <div className="border-t border-line bg-bg px-5 py-3">{footer}</div>}
        </RD.Content>
      </RD.Portal>
    </RD.Root>);
}
