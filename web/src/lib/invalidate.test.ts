import { describe, expect, it, vi } from "vitest";
import type { QueryClient } from "@tanstack/react-query";
import { afterJobChange, afterListingChange, afterStackChange, afterWishlistChange } from "./invalidate";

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
});
