import type { QueryClient } from "@tanstack/react-query";
import { QK } from "./queryKeys";

const invalidate = (qc: QueryClient, keys: readonly string[]) => { for (const k of keys) qc.invalidateQueries({ queryKey: [k] }); };

/** Everything that shows stacks, money or sold items: call after any add / edit / move / sell / remove of a stack. */
export const STACK_KEYS = [QK.collection, QK.dashboard, QK.exits, QK.sales, QK.bundles, QK.trade, QK.deckCards, QK.places, QK.decks] as const;
export const afterStackChange = (qc: QueryClient) => invalidate(qc, STACK_KEYS);

/** The selling side: listings, queue, sale status, mystery boxes. */
export const afterListingChange = (qc: QueryClient) => invalidate(qc, [QK.publishQueue, QK.collection, QK.sales, QK.mystery, QK.dashboard, QK.trade]);

/** A wishlist entry or its target changed (alerts are re-evaluated by the server). */
export const afterWishlistChange = (qc: QueryClient) => invalidate(qc, [QK.wishlist, QK.alerts]);

/** A background job was started or finished. */
export const afterJobChange = (qc: QueryClient) => invalidate(qc, [QK.jobs]);

/** Settings jobs: the job list plus what the job changed. */
export const afterCatalogChange = (qc: QueryClient) => invalidate(qc, [QK.jobs, QK.sets]);
export const afterJaSetsChange = (qc: QueryClient) => invalidate(qc, [QK.jobs, QK.jaSets, QK.filters]);
export const afterDeckDataChange = (qc: QueryClient) => invalidate(qc, [QK.jobs, QK.deckData]);
export const afterCardImagesChange = (qc: QueryClient) => invalidate(qc, [QK.jobs, QK.cardImages]);

/** A price fetch or refresh finished: every price on screen may have moved, so the whole cache. */
export const afterPriceFetch = (qc: QueryClient) => { qc.invalidateQueries(); };

/** The phone (or the scan drawer) added a card. */
export const afterScanAdd = (qc: QueryClient) => invalidate(qc, [QK.collection, QK.cards, QK.card, QK.deckCards]);

/** An alert was created, edited, deleted or read. */
export const afterAlertsChange = (qc: QueryClient) => invalidate(qc, [QK.alerts]);
