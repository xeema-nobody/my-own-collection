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
