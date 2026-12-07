import { useEffect } from "react";
import { useSearchParams } from "react-router-dom";

/** `?add=<name>` opens a page's Add dialog (the Add menu links to it). The flag is cleared at once, so a reload or Back does not reopen it. */
export function useAddFlag(name: string, open: () => void, enabled = true) {
  const [sp, setSp] = useSearchParams();
  const hit = enabled && sp.get("add") === name;
  useEffect(() => {
    if (!hit) return;
    open();
    const next = new URLSearchParams(sp); next.delete("add");
    setSp(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hit]);
}
