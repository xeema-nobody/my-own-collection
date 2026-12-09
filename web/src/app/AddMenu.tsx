import { useState } from "react";
import { Link } from "react-router-dom";
import * as Popover from "@radix-ui/react-popover";
import { Plus } from "lucide-react";

/** Where each way of adding something lives (the existing dialogs stay on those pages). */
export const ADD_ITEMS = [
  { label: "Add a card", hint: "search the catalog, add from the card page", to: "/catalog" },
  { label: "Add a sealed product", hint: "opens the Add sealed product dialog", to: "/collection/sealed?add=sealed" },
  { label: "Add an other item", hint: "opens the Add item dialog", to: "/collection/others?add=other" },
  { label: "Scan with the phone", hint: "opens the QR code to scan with the phone", to: "/collection/singles?add=scan" },
  { label: "Buy a bundle", hint: "cards bought together for one price", to: "/collection/singles?add=bundle" },
] as const;

export default function AddMenu() {
  const [open, setOpen] = useState(false);
  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger className="inline-flex items-center gap-1 rounded bg-accent px-2.5 py-1.5 text-sm font-medium text-white hover:opacity-90" aria-label="Add">
        <Plus size={14} aria-hidden />Add
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={6} className="z-50 w-72 rounded-lg border border-line bg-surface p-1 shadow-card">
          <ul>{ADD_ITEMS.map((i) => (
            <li key={i.label}><Link to={i.to} onClick={() => setOpen(false)} className="block rounded px-3 py-2 text-sm hover:bg-surface-2">
              <span className="font-medium">{i.label}</span><span className="block text-xs text-muted">{i.hint}</span></Link></li>))}
          </ul>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>);
}
