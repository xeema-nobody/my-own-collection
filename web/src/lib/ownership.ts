import { useState } from "react";

/** Second axis on every inventory row: your own collection or stock you sell (a row with none is selling). */
export type Ownership = "own" | "selling";
export type OwnershipScope = Ownership | "all";
const KEY = "moc.ownership";

/** Last ownership picked in an add form, remembered per device. Default: selling. */
export function loadOwnership(): Ownership {
  try { return localStorage.getItem(KEY) === "own" ? "own" : "selling"; } catch { return "selling"; }
}
export function saveOwnership(v: Ownership) {
  try { localStorage.setItem(KEY, v); } catch { /* ignore */ }
}
/** State for an add form: starts from the remembered choice, writes every change back. */
export function useOwnership() {
  const [v, set] = useState<Ownership>(loadOwnership);
  return [v, (n: Ownership) => { set(n); saveOwnership(n); }] as const;
}
export const OWNERSHIP_LABEL: Record<Ownership, string> = { own: "Own", selling: "Selling" };
export const opposite = (o: Ownership): Ownership => (o === "own" ? "selling" : "own");
