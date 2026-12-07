import { useCallback, useMemo, useState } from "react";

/** Checkbox selection over a list of ids: toggle one, toggle all visible, clear. */
export function useSelection<T = string>(initial: Iterable<T> = []) {
  const [set, setSet] = useState<Set<T>>(() => new Set(initial));
  const toggle = useCallback((id: T) => setSet((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; }), []);
  /** All of `ids` selected -> unselect them; otherwise select them all. */
  const toggleAll = useCallback((ids: T[]) => setSet((s) => (ids.length > 0 && ids.every((i) => s.has(i)) ? new Set([...s].filter((i) => !ids.includes(i))) : new Set([...s, ...ids]))), []);
  const clear = useCallback(() => setSet(new Set()), []);
  const has = useCallback((id: T) => set.has(id), [set]);
  const ids = useMemo(() => [...set], [set]);
  return { set, ids, size: set.size, has, toggle, toggleAll, clear, setSet };
}
