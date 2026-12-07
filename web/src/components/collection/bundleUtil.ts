import { useEffect, useState } from "react";

/** Value that follows `v` after `ms` of quiet (the preview is not re-requested on every key press). */
export function useDebounced<T>(v: T, ms = 250): T {
  const [d, setD] = useState(v);
  const wait = (globalThis as { __MOC_DEBOUNCE_MS__?: number }).__MOC_DEBOUNCE_MS__ ?? ms;   // tests set it to 0, production never does
  useEffect(() => { const t = setTimeout(() => setD(v), wait); return () => clearTimeout(t); }, [v, wait]);
  return d;
}

export const SOURCE_LABEL: Record<string, string> = { listing: "Listed", value: "Our price", manual: "Typed", missing: "No price" };
