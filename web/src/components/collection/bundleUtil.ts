import { useEffect, useState } from "react";

/** Euros typed by the user -> cents, null when empty or not a number (never 0 for "nothing typed"). */
export const eurosToCents = (v: string): number | null => {
  const n = Number(v.trim().replace(",", "."));
  return v.trim() !== "" && Number.isFinite(n) && n >= 0 ? Math.round(n * 100) : null;
};
export const centsToEuros = (c: number | null | undefined) => c == null ? "" : (c / 100).toFixed(2);

/** Value that follows `v` after `ms` of quiet (the preview is not re-requested on every key press). */
export function useDebounced<T>(v: T, ms = 250): T {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

export const SOURCE_LABEL: Record<string, string> = { listing: "Listed", value: "Our price", manual: "Typed", missing: "No price" };
