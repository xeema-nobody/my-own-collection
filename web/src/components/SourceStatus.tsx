import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ago, api, SCRAPED_SOURCES, safeUrl } from "../lib/api";
import { refreshCardPrices } from "./CardFetch";
import { variantLabel } from "../lib/variants";
import { Badge, Button, SourceDot } from "./ui";

const TONE: Record<string, "ok" | "warn" | "neutral" | "danger"> = { ok: "ok", needs_match: "warn", not_found: "neutral" };

/** alt.xyz has no product page to match: it searches, then keeps the sold tiles of this print. Say what it used and kept. */
function AltSummary({ url, sales }: { url?: string | null; sales: any[] }) {
  const mine = sales.filter((s) => (s.source ?? s.created_by) === "altxyz");
  let query: string | null = null;
  try { query = url ? new URL(url).searchParams.get("query") : null; } catch { /* bad url: no query shown */ }
  const titles = new Map<string, number>();
  mine.forEach((s) => titles.set(s.title, (titles.get(s.title) ?? 0) + 1));
  const last = mine.map((s) => String(s.sold_at).slice(0, 10)).sort().pop();
  return (
    <div className="ml-4 mt-1 space-y-0.5 text-xs text-muted">
      {query && <div>Search: <span className="font-mono text-fg">{query}</span></div>}
      <div>{mine.length ? `${mine.length} sold listings kept` : "No sold listings kept"}{last ? ` · last sale ${last}` : ""} · only the same number, name, set and language count</div>
      {[...titles].slice(0, 3).map(([t, n]) => <div key={t}>matched: <span className="text-fg">{t}</span> ×{n}</div>)}
    </div>);
}

/** Last fetch outcome per scraped source + product match picker. */
export default function SourceStatus({ cardId, sales = [], variant }: { cardId: string; sales?: any[]; variant?: string }) {
  const qc = useQueryClient();
  const log = useQuery({ queryKey: ["fetch-status", cardId, variant ?? ""], queryFn: () => api.fetchStatus(cardId, variant) });
  const match = useQuery({ queryKey: ["match", cardId], queryFn: () => api.cardMatches(cardId) });
  const use = useMutation({
    mutationFn: async (a: { source: string; url: string }) => {
      await api.confirmMatch(cardId, a.source, a.url);
      await api.fetchCardPrices(cardId, { sources: [a.source], force: true, ...(variant ? { variant } : {}) });
    },
    onSettled: () => { refreshCardPrices(qc, cardId); qc.invalidateQueries({ queryKey: ["jobs"] }); },
  });
  const find = useMutation({ mutationFn: () => api.findVariants(cardId), onSettled: () => { refreshCardPrices(qc, cardId); qc.invalidateQueries({ queryKey: ["card", cardId] }); } });
  const reset = useMutation({
    mutationFn: (source: string) => api.clearMatch(cardId, source),
    onSettled: () => refreshCardPrices(qc, cardId),
  });
  if (!log.data) return null;
  return (
    <div className="space-y-2 text-sm">
      {SCRAPED_SOURCES.map((s) => {
        const l = log.data[s], m = match.data?.[s];
        return (
          <div key={s}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="w-36 font-medium"><SourceDot source={s} /></span>
              {l ? <Badge tone={TONE[l.status] ?? "danger"}>{l.status}</Badge> : <span className="text-muted">not fetched</span>}
              {l && <span className="text-muted">{ago(l.fetched_at)}{l.detail ? ` · ${l.detail}` : ""}</span>}
              {safeUrl(l?.url) && <a className="underline" href={safeUrl(l?.url)} target="_blank" rel="noreferrer">open</a>}
              {m?.url && <span className="text-xs" title="Matched product: different versions / prints of the same card have different prices">
                matched print: <b>{m.product?.title ?? m.product?.version ?? m.product?.slug}</b> <span className="font-mono text-muted">{m.product?.slug}</span></span>}
              {s === "pricecharting" && Object.entries(m?.variants ?? {}).map(([v, u]) => safeUrl(u as string) &&
                <a key={v} className="underline" href={safeUrl(u as string)} target="_blank" rel="noreferrer" title="Product page of this variant">open {variantLabel(v)}</a>)}
              {s === "pricecharting" && <Button size="sm" variant="ghost" disabled={find.isPending} onClick={() => find.mutate()}
                title="Reads one PriceCharting search page: which Reverse / Poké Ball / Master Ball prints exist for this card">{find.isPending ? "Looking…" : "Find variants"}</Button>}
              {m?.url && m.confirmed_by && <Button size="sm" variant="ghost" disabled={reset.isPending} onClick={() => reset.mutate(s)}>Reset match ({m.confirmed_by})</Button>}
            </div>
            {s === "altxyz" && l && <AltSummary url={l.url} sales={sales} />}
            {m?.candidates?.length > 0 && !(m.url && m.confirmed_by === "user") && (
              <ul className="ml-4 mt-1 space-y-1">
                <li className="text-xs text-muted">Several versions / prints share this card number and their prices differ: check the product page before choosing.</li>
                {m.candidates.map((c: any) => (
                  <li key={c.url} className="flex flex-wrap items-center gap-2">
                    <a className="underline" href={safeUrl(c.url)} target="_blank" rel="noreferrer">{c.title}</a>
                    {c.set_name && <span className="text-muted">{c.set_name}</span>}
                    <span className="font-mono text-xs text-muted">{c.product?.version ? `${c.product.version} · ` : ""}{c.product?.slug}</span>
                    <Button size="sm" variant="secondary" disabled={use.isPending} onClick={() => use.mutate({ source: s, url: c.url })}>Use this</Button>
                  </li>))}
              </ul>)}
          </div>);
      })}
      {(use.error || reset.error || find.error) && <p className="text-danger">{String(use.error ?? reset.error ?? find.error)}</p>}
    </div>
  );
}
