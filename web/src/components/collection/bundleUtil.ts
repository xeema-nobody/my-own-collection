import { useEffect, useState } from "react";

/** Value that follows `v` after `ms` of quiet (the preview is not re-requested on every key press). */
export function useDebounced<T>(v: T, ms = 250): T {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

export const SOURCE_LABEL: Record<string, string> = { listing: "Listed", value: "Our price", manual: "Typed", missing: "No price" };
