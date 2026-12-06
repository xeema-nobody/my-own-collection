import { describe, expect, it } from "vitest";
import { canonicalVariant, variantLabel, variantTag } from "./variants";
import { wantLabel } from "./wishlist";

describe("variants (Step 16B)", () => {
  it("labels the canonical keys and folds the reverse alias", () => {
    expect(variantLabel("pokeBall")).toBe("Poké Ball");
    expect(variantLabel("masterBall")).toBe("Master Ball");
    expect(variantLabel("reverseHolofoil")).toBe("Reverse Holo");
    expect(variantLabel("reverse")).toBe("Reverse Holo");
    expect(canonicalVariant("reverse")).toBe("reverseHolofoil");
    expect(variantLabel(null)).toBe("Normal");
    expect(variantLabel("somethingNew")).toBe("somethingNew");
  });
  it("tables show nothing for the plain print", () => {
    expect(variantTag(null)).toBe("");
    expect(variantTag("normal")).toBe("");
    expect(variantTag("masterBall")).toBe("Master Ball");
  });
  it("wishlist label carries the variant", () => {
    expect(wantLabel({ grading: null })).toBe("raw");
    expect(wantLabel({ grading: null, variant: "pokeBall" })).toBe("raw · Poké Ball");
    expect(wantLabel({ grading: { company: "PSA", grade: 9 }, variant: "normal" })).toBe("PSA 9");
  });
});
