import { useUrlState } from "../lib/urlState";

/** URL-backed state of a list page (filters, sort, order, page) on top of `useUrlState`, plus the sort toggle every list repeated:
 *  the same column flips the direction, another column starts with its default direction (`order` empty = the column's default).
 *  `dirOf` says which direction a (sort, order) pair means. */
export function useListState<T extends Record<string, string>>(defaults: T, dirOf: (sort: string, order: string) => "asc" | "desc") {
  const [f, set] = useUrlState(defaults);
  const dir = dirOf(f.sort ?? "", f.order ?? "");
  const sortBy = (key: string) => { if (key) set((f.sort === key ? { order: dir === "desc" ? "asc" : "desc" } : { sort: key, order: "" }) as unknown as Partial<T>); };
  return { f, set, dir, sortBy };
}
