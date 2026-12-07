import { useEffect, useMemo, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { BundlePreview, BundleRecord } from "../lib/api";
import { afterStackChange } from "../lib/invalidate";
import { centsToInput } from "../lib/money";
import { useDebounced } from "./useDebounced";

/** The server-side preview of a bundle dialog (sale or purchase): the request body is debounced, `null` and empty rows never fire,
 *  `stale` = the shown preview is not for the body on screen yet, `ready` = the preview is ok and current. The dialog only
 *  shows what the preview endpoint returns; the confirm call and the result record live here too. */
export function useBundleDialog<B>(o: {
  name: string; open: boolean; rowCount: number; body: B | null; preview: (b: B) => Promise<BundlePreview>; submit: (b: B) => Promise<BundleRecord>;
  onSaved?: () => void; also?: boolean; onClose: () => void; onDone: () => void;
  /** Sale: the "Buyer pays" field follows the server's reference total until the user types a price. */
  defaultTotal?: { typed: boolean; set: (cents: string) => void };
}) {
  const qc = useQueryClient();
  const [result, setResult] = useState<BundleRecord | null>(null);
  const key = useDebounced(JSON.stringify(o.body));
  const pv = useQuery({ queryKey: [o.name, key], enabled: o.open && o.body !== null && key !== "null" && o.rowCount > 0,
    queryFn: () => o.preview(JSON.parse(key) as B), placeholderData: keepPreviousData, retry: false });
  const p = o.body ? pv.data : undefined;
  const byId = useMemo(() => new Map((p?.items ?? []).map((x) => [x.id, x])), [p]);
  const confirm = useMutation({ mutationFn: () => o.submit(o.body!), onSuccess: (r) => { setResult(r); afterStackChange(qc); o.onSaved?.(); } });
  const { defaultTotal } = o;
  useEffect(() => {
    if (defaultTotal && !defaultTotal.typed && p?.reference_total != null) defaultTotal.set(centsToInput(p.reference_total));
  }, [p, defaultTotal?.typed]);   // eslint-disable-line react-hooks/exhaustive-deps
  const close = () => { const done = !!result; confirm.reset(); setResult(null); o.onClose(); if (done) o.onDone(); };
  const stale = key !== JSON.stringify(o.body) || pv.isFetching;
  const can = !!p && p.ok && !stale && !confirm.isPending && o.body !== null && (o.also ?? true);
  return { p, pv, byId, confirm, result, close, stale, can };
}
