import type { Platform } from "../../lib/api";

export const PLATFORMS: { value: Platform; label: string }[] = [
  { value: "vinted", label: "Vinted" }, { value: "cardmarket", label: "Cardmarket" }, { value: "ebay", label: "eBay" },
  { value: "marktplaats", label: "Marktplaats" }, { value: "other", label: "Other" }];
export const PLATFORM_LABEL = Object.fromEntries(PLATFORMS.map((p) => [p.value, p.label])) as Record<Platform, string>;
