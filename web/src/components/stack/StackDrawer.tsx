import { Link } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, TriangleAlert } from "lucide-react";
import { api, money, type CollectionRow } from "../../lib/api";
import { fetchErrorText } from "../BulkFetch";
import SourceCompare from "../SourceCompare";
import { detail, whyEstimated } from "../collection/parts";
import { GradingLines } from "../collection/GradingColumns";
import { MoveOwnership } from "../MoveOwnership";
import PlaceChips from "../PlaceChips";
import OwnedBadge from "../OwnedBadge";
import SoldHistory from "../collection/SoldHistory";
import RemoveStack from "../collection/RemoveStack";
import MoveToDeck from "../collection/MoveToDeck";
import OpenProduct from "../collection/OpenProduct";
import SalePanel from "../collection/SalePanel";
import PhotosPanel from "../collection/PhotosPanel";
import { Badge, Button } from "../ui";
import { afterJobChange } from "../../lib/invalidate";
import CopyConditions from "./CopyConditions";
import CostSection from "./CostSection";
import OriginLine from "./OriginLine";
import UnitPrice from "./UnitPrice";
import { StackSection } from "./StackSection";

/** The drawer of one stack: value and cost, price fetch, cost edit, places, sale, photos, open / move / sell / remove, source compare. */
export default function StackDrawer({ i, onGone, onPublish }: { i: CollectionRow; onGone?: () => void; onPublish?: (id: string) => void }) {
  const why = whyEstimated(i);
  // Others and non-Pokémon sealed carry a typed price; there is nothing to scrape or match for them
  const manualSealed = i.card?.kind === "sealed" && !!i.card?.tcg && i.card.tcg !== "pokemon";
  const qc = useQueryClient();
  const fetchStack = useMutation({ mutationFn: () => api.fetchPrices({ mode: "stack", stack_id: i.id }),
    onSettled: () => afterJobChange(qc) });
  return (
    <div className="space-y-4">
      <div className="flex gap-4">
        {i.card?.images?.small && <img src={i.card.images.small} alt="" className="h-36 rounded" />}
        <div className="space-y-1 text-sm">
          <div className="text-muted">{i.card?.set?.name}{i.card?.kind === "sealed" ? "" : ` #${i.card?.number}`} · {detail(i)} · ×{i.quantity}</div>
          <div className="num">Value <span className="text-lg font-semibold">{i.needs_price ? "not priced" : money(i.value)}</span>
            {i.source && <span className="text-muted"> · {i.source}{i.thin && i.sample_size ? ` · only ${i.sample_size} sold` : ""}</span>}</div>
          <div className="num text-muted">Cost {money(i.cost)}{i.pl != null && <> · P/L <span className={i.pl >= 0 ? "text-ok" : "text-danger"}>{money(i.pl)}</span></>}</div>
          {i.needs_price && i.ref_raw_value != null && <div className="text-muted">Raw copy ≈ {money(i.ref_raw_value)}, not counted.</div>}
          {why && <div className="flex items-start gap-1 text-warn"><TriangleAlert size={14} className="mt-0.5 shrink-0" />{why}</div>}
          <div className="flex gap-2 pt-1">
            {!manualSealed && <Link to={`/cards/${encodeURIComponent(i.card_id)}`}><Button variant="secondary" size="sm">{i.card?.kind === "sealed" ? "Open product (prices, matches)" : "Open card"}</Button></Link>}
            <Link to={`/alerts?stack=${i.id}`}><Button variant="secondary" size="sm"><Bell size={12} />Create alert</Button></Link>
            {!manualSealed && <Button variant="secondary" size="sm" disabled={fetchStack.isPending} onClick={() => fetchStack.mutate()}>Fetch prices for this stack</Button>}
          </div>
          {fetchStack.error && <div className="text-danger">{fetchErrorText(fetchStack.error)}</div>}
          {fetchStack.isSuccess && <div className="text-muted">Fetch started: progress shows at the top of the page.</div>}
        </div>
      </div>
      {i.grade_upside && <GradingLines u={i.grade_upside} />}
      {(i.card?.kind === "other" || manualSealed) && <UnitPrice i={i} />}
      <CostSection i={i} />
      <OriginLine origins={i.origins} quantity={i.quantity} />
      <StackSection label="Places" title="Where"><PlaceChips i={i} max={6} /><div><OwnedBadge i={i} /></div></StackSection>
      {i.ownership === "own"
        ? <>
            <p className="rounded border border-line p-3 text-sm text-muted"><Badge tone="accent">Own</Badge> Part of your own collection: it cannot be put on a sale list, published or packed. Move it to Selling first.</p>
            {!i.grading && i.card?.kind !== "sealed" && i.card?.kind !== "other" && <CopyConditions id={i.id} quantity={i.quantity} condition={i.condition} copy_conditions={i.copy_conditions} />}
          </>
        : <SalePanel key={i.id} id={i.id} sale={i.sale} quantity={i.quantity} name={i.card?.name ?? "card"} onPublish={onPublish}
            conditions={i.grading || i.card?.kind === "sealed" || i.card?.kind === "other" ? undefined : { condition: i.condition, copy_conditions: i.copy_conditions }} />}
      <PhotosPanel key={`photos-${i.id}`} id={i.id} graded={!!i.grading} quantity={i.quantity} />
      {i.card?.kind === "sealed" && <OpenProduct id={i.id} quantity={i.quantity} name={i.card?.name ?? "product"}
        setId={i.card?.set?.ref_id} setName={i.card?.set?.name} language={i.language ?? "en"} onDone={onGone} />}
      {!i.grading && i.card?.kind !== "sealed" && (i.sale?.status ?? "none") === "none" && <MoveToDeck id={i.id} quantity={i.quantity} name={i.card?.name ?? "card"} onDone={onGone} />}
      <MoveOwnership kind="collection" id={i.id} quantity={i.quantity} ownership={i.ownership ?? "selling"} name={i.card?.name ?? "card"} onDone={onGone} />
      <SoldHistory cardId={i.card_id} />
      <RemoveStack id={i.id} quantity={i.quantity} name={i.card?.name ?? "card"} cost={i.cost} own={i.ownership === "own"} onDone={onGone} />
      <SourceCompare row={i} />
    </div>);
}
