import { useQuery } from "@tanstack/react-query";
import { api, money } from "../../lib/api";
import { exitDetail, exitNet, exitTotal } from "../../lib/exits";
import { exitLabel } from "./RemoveStack";
import { StackSection } from "../stack/StackSection";

/** What already left this card (sold / gifted / removed), from `/exits?card_id=`: which copy, where it was published,
 *  what came in. Nothing is rendered when the card has no history. */
export default function SoldHistory({ cardId }: { cardId: string }) {
  const q = useQuery({ queryKey: ["exits", "card", cardId], queryFn: () => api.collectionExitsOf(cardId) });
  const rows = Array.isArray(q.data) ? q.data : [];
  if (rows.length === 0) return null;
  return (
    <StackSection label="Sold history" title="Sold">
      <ul className="divide-y divide-line text-muted">
        {rows.slice(0, 10).map((x) => {
          const net = exitNet(x), total = exitTotal(x);
          const detail = exitDetail(x);
          return <li key={x.id} className="flex flex-wrap items-baseline justify-between gap-x-3 py-1">
            <span>×{x.quantity}{detail ? ` · ${detail}` : ""}{x.bundle_id ? " · in a bundle" : ""}</span>
            <span className="num">{exitLabel(x.reason)}{x.reason === "sold" && total != null ? ` ${money(total, x.currency)}` : ""}{net != null && net !== total ? ` · received ${money(net, x.currency)}` : ""}{x.platform ? ` · ${x.platform}` : ""} · {x.date}</span>
          </li>; })}
      </ul>
    </StackSection>);
}
