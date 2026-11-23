import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Place } from "./api";

const KEY = "moc.place";

/** Last place picked in an add form, remembered per device ("" = no place). */
export function loadPlace(): string {
  try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; }
}
export function savePlace(v: string) {
  try { v ? localStorage.setItem(KEY, v) : localStorage.removeItem(KEY); } catch { /* ignore */ }
}
/** State for an add form: starts from the remembered place (dropped when that place is gone), writes every change back. */
export function usePlacePick() {
  const [v, set] = useState<string>(loadPlace);
  return [v, (n: string) => { set(n); savePlace(n); }] as const;
}

export const usePlaces = () => useQuery({ queryKey: ["places"], queryFn: api.places, staleTime: 30_000 });

/** Options for a Select, in tree order (the API sorts by name; children follow their parent), indented by depth. */
export function placeOptions(places: Place[]): { value: string; label: string }[] {
  const kids = new Map<string | null, Place[]>();
  for (const p of places) kids.set(p.parent_id, [...(kids.get(p.parent_id) ?? []), p]);
  const out: { value: string; label: string }[] = [];
  const walk = (parent: string | null, depth: number) => {
    for (const p of kids.get(parent) ?? []) {
      out.push({ value: p.id, label: `${"· ".repeat(depth)}${p.name} (${p.type})` });
      walk(p.id, depth + 1);
    }
  };
  walk(null, 0);
  return out;
}
/** "Box / Binder" path of a place id, "" when unknown. */
export const placePath = (places: Place[] | undefined, id: string) => places?.find((p) => p.id === id)?.path ?? "";

/** Group heading of a list row: the place holding most of its copies ("No place" when none is placed). */
export function groupOf(i: { places?: { path: string; quantity: number }[] }): string {
  const ps = i.places ?? [];
  return ps.length ? ps.reduce((a, b) => (b.quantity > a.quantity ? b : a)).path : "No place";
}
