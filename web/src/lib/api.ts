// Single API client: all backend calls go through here (Step 20C: the calls live in lib/api/<domain>.ts, this file composes `api`
// from them and re-exports every type, so importers of lib/api do not change).
import { adminApi } from "./api/admin";
import { alertsApi } from "./api/alerts";
import { bundlesApi } from "./api/bundles";
import { catalogApi } from "./api/catalog";
import { collectionApi } from "./api/collection";
import { decksApi } from "./api/decks";
import { mtgApi } from "./api/mtg";
import { mysteryApi } from "./api/mystery";
import { photosApi } from "./api/photos";
import { placesApi } from "./api/places";
import { publishApi } from "./api/publish";
import { scanApi } from "./api/scan";
import { tradeApi } from "./api/trade";
import { wishlistApi } from "./api/wishlist";
export * from "./api/admin";
export * from "./api/alerts";
export * from "./api/bundles";
export * from "./api/catalog";
export * from "./api/collection";
export * from "./api/decks";
export * from "./api/mtg";
export * from "./api/mystery";
export * from "./api/photos";
export * from "./api/places";
export * from "./api/publish";
export * from "./api/scan";
export * from "./api/trade";
export * from "./api/types";
export * from "./api/wishlist";
export { ApiError, setApiGame, getApiGame } from "./api/http";

/** Scraped/upstream urls end up in href: only http(s) may become a link (blocks javascript:). */
export const safeUrl = (u: string | null | undefined): string | undefined =>
  u && /^https?:\/\//i.test(u) ? u : undefined;

export const money = (cents: number | null | undefined, cur = "EUR") =>
  cents == null ? "—" : new Intl.NumberFormat(undefined, { style: "currency", currency: cur }).format(cents / 100);

export const ago = (iso: string | null | undefined) => {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso.endsWith("Z") || /[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z").getTime()) / 1000;
  if (s < 90) return "just now";
  if (s < 5400) return `${Math.round(s / 60)} min ago`;
  if (s < 129600) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
};

export const api = {
  ...tradeApi,
  ...bundlesApi,
  ...wishlistApi,
  ...placesApi,
  ...alertsApi,
  ...photosApi,
  ...publishApi,
  ...scanApi,
  ...mysteryApi,
  ...mtgApi,
  ...adminApi,
  ...decksApi,
  ...catalogApi,
  ...collectionApi,
};
