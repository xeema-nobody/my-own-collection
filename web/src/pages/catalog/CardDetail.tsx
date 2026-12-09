import { QueryError } from "../../components/QueryState";
import { useState } from "react";
import { useParams } from "react-router-dom";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import PriceChart from "../../components/PriceChart";
import PriceMatrix from "../../components/PriceMatrix";
import CardFetch from "../../components/CardFetch";
import CatalogPrice from "../../components/CatalogPrice";
import SourceStatus from "../../components/SourceStatus";
import SalesList from "../../components/SalesList";
import { CompareCopies } from "../../components/SourceCompare";
import CardCollection from "../../components/CardCollection";
import CardWishlist from "../../components/CardWishlist";
import { Badge, SegmentedControl, Section } from "../../components/ui";
import { variantLabel } from "../../lib/variants";
import { usePriceGrade } from "../../lib/priceGrade";


export default function CardDetail() {
  const id = decodeURIComponent(useParams().id!);
  const [variant, setVariant] = useState("");
  const card = useQuery({ queryKey: ["card", id, variant], queryFn: () => api.card(id, variant || undefined), placeholderData: keepPreviousData });
  const matches = useQuery({ queryKey: ["match", id], queryFn: () => api.cardMatches(id) });
  const owned = useQuery({ queryKey: ["owned-values", id], queryFn: () => api.ownedItems(id) });
  const rawCompare = useQuery({ queryKey: ["compare", id, variant], queryFn: () => api.cardCompare(id, variant ? { variant } : {}) });
  const multi = (card.data?.variants?.length ?? 0) > 1;
  const sel = multi ? (variant || card.data.variants[0]) : undefined;      // the version every block below shows
  const isBase = !multi || sel === card.data.variants[0];
  const pg = usePriceGrade(id, sel);

  if (card.isLoading) return <p>Loading…</p>;
  if (card.error) return <QueryError q={card} label="Card" />;
  const c = card.data;

  return (
    <div className="grid gap-8 md:grid-cols-[340px_1fr]">
      <img src={c.images?.large} alt={c.name} className="w-full max-w-sm self-start rounded-lg shadow-card md:sticky md:top-20" />
      <div className="max-w-5xl space-y-5">
        <div><h1 className="text-3xl font-semibold tracking-tight">{c.name}{c.language === "ja" && <span className="ml-3 align-middle"><Badge title="Japanese print">JA</Badge></span>}</h1>
          <p className="text-muted">{c.set?.name} · #{c.number}{c.set?.printed_total ? `/${c.set.printed_total}` : ""} · {c.rarity} · {c.types?.join(", ")}</p>
          {c.flavor_text && <p className="mt-1 text-sm italic">{c.flavor_text}</p>}</div>

        <Section title="Prices" collapsible id="card-prices">
          <div className="mb-1 flex flex-wrap items-center gap-3">
            <h3 className="text-sm font-semibold">Version</h3>
            {multi && <SegmentedControl label="Version" value={sel} onChange={setVariant}
              options={c.variants.map((v: string) => ({ value: v, label: variantLabel(v) }))} />}
            {!multi && <span className="text-sm text-muted">{variantLabel(c.variants?.[0])}</span>}
          </div>
          <div className="mb-3">
            {rawCompare.data ? <CompareCopies matches={matches.data} copies={[
              { label: isBase ? "Raw copy" : `Raw copy · ${variantLabel(sel)}`, row: rawCompare.data },
              ...(owned.data?.items ?? []).filter((i: any) => i.grading).map((i: any) =>
                ({ label: `Owned: ${i.grading.company} ${i.grading.grade} × ${i.quantity}`, row: i }))]} />
              : <p className="text-sm text-muted">Loading…</p>}
          </div>
          <CatalogPrice card={c} />
          <CardFetch cardId={id} variant={sel} variantLabel={multi && !isBase ? variantLabel(sel) : undefined} />
          <PriceMatrix pg={pg} />
        </Section>

        <Section title={multi && !isBase ? `Sources · ${variantLabel(sel)}` : "Sources"} collapsible id="card-sources" defaultOpen={location.hash === "#card-sources"}><SourceStatus cardId={id} sales={c.sales ?? []} variant={sel} /></Section>

        <SalesList sales={c.sales ?? []} stats={c.sales_stats ?? []} />

        <Section title={multi && !isBase ? `Price history · ${variantLabel(sel)}` : "Price history"} collapsible id="card-history"><PriceChart cardId={id} pg={pg} /></Section>

        <CardCollection card={c} />
        <CardWishlist card={c} />
      </div>
    </div>
  );
}
