import { describe, expect, it, vi } from "vitest";
import type { QueryClient } from "@tanstack/react-query";
import { afterAlertsChange, afterCardImagesChange, afterCatalogChange, afterDeckDataChange, afterJaSetsChange, afterPriceFetch, afterScanAdd, afterJobChange, afterListingChange, afterStackChange, afterWishlistChange } from "./invalidate";

const run = (fn: (qc: QueryClient) => void) => {
  const spy = vi.fn();
  fn({ invalidateQueries: spy } as unknown as QueryClient);
  return spy.mock.calls.map((c) => c[0].queryKey[0]);
};

describe("invalidation groups", () => {
  it("a stack change refreshes collection, dashboard, exits, sales and trade", () => {
    expect(run(afterStackChange)).toEqual(expect.arrayContaining(["collection", "dashboard", "exits", "sales", "bundles", "trade", "deck-cards", "places"]));
  });
  it("listing change refreshes the queue and sales", () => {
    expect(run(afterListingChange)).toEqual(expect.arrayContaining(["publish-queue", "collection", "sales"]));
  });
  it("wishlist change refreshes alerts too", () => { expect(run(afterWishlistChange)).toEqual(["wishlist", "alerts"]); });
  it("job change refreshes jobs", () => { expect(run(afterJobChange)).toEqual(["jobs"]); });
  it("settings jobs refresh the job list and what they changed", () => {
    expect(run(afterCatalogChange)).toEqual(["jobs", "sets"]);
    expect(run(afterJaSetsChange)).toEqual(["jobs", "ja-sets", "filters"]);
    expect(run(afterDeckDataChange)).toEqual(["jobs", "deck-data"]);
    expect(run(afterCardImagesChange)).toEqual(["jobs", "card-images"]);
  });
  it("a scan add refreshes the collection, cards and deck cards", () => { expect(run(afterScanAdd)).toEqual(["collection", "cards", "card", "deck-cards"]); });
  it("alerts group refreshes alerts", () => { expect(run(afterAlertsChange)).toEqual(["alerts"]); });
  it("a price fetch invalidates the whole cache (no key)", () => {
    const spy = vi.fn();
    afterPriceFetch({ invalidateQueries: spy } as unknown as QueryClient);
    expect(spy).toHaveBeenCalledWith();
  });
});
