import { describe, expect, it } from "vitest";
import { BUILTIN_PRESETS, COLLECTION_DEFAULTS, activeFilterCount, eurosToCentsParam, toApiQuery } from "./collectionList";

describe("collection list helpers", () => {
  it("converts euros to cents, blank on bad input", () => {
    expect(eurosToCentsParam("1")).toBe("100");
    expect(eurosToCentsParam("1,5")).toBe("150");
    expect(eurosToCentsParam("0")).toBe("0");
    expect(eurosToCentsParam("")).toBe("");
    expect(eurosToCentsParam("abc")).toBe("");
    expect(eurosToCentsParam("-2")).toBe("");
  });
  it("maps the URL state to API params (cents, page_size)", () => {
    const q = toApiQuery({ ...COLLECTION_DEFAULTS, price_max: "2.5", size: "100", set: "base1" });
    expect(q).toMatchObject({ price_max: "250", price_min: "", page_size: "100", set: "base1", sort: "added", page: "1" });
    expect("size" in q).toBe(false);
  });
  it("counts active filters, not sort or paging", () => {
    expect(activeFilterCount(COLLECTION_DEFAULTS)).toBe(0);
    expect(activeFilterCount({ ...COLLECTION_DEFAULTS, sort: "value", page: "4", grader: "PSA", pl: "negative" })).toBe(2);
  });
});

describe("grading upside params (Step 11)", () => {
  it("columns off: no grading params, exactly the old request", () => {
    const q = toApiQuery({ ...COLLECTION_DEFAULTS }, "singles", false);
    expect(q).not.toHaveProperty("grade_company");
    expect(q).not.toHaveProperty("grading_fee");
  });
  it("columns on: grader (default PSA) and the fee in euros become cents", () => {
    expect(toApiQuery({ ...COLLECTION_DEFAULTS, grading_fee: "30" }, "singles", true)).toMatchObject({ grade_company: "PSA", grading_fee: "3000" });
    expect(toApiQuery({ ...COLLECTION_DEFAULTS, grade_company: "BGS", grading_fee: "" }, "singles", true)).toMatchObject({ grade_company: "BGS", grading_fee: "" });
  });
  it("worth_grading or sort=upside alone also sends the grader; other kinds never send any", () => {
    expect(toApiQuery({ ...COLLECTION_DEFAULTS, worth_grading: "true" }, "singles", false)).toMatchObject({ grade_company: "PSA", worth_grading: "true" });
    expect(toApiQuery({ ...COLLECTION_DEFAULTS, sort: "upside" }, "singles", false)).toMatchObject({ grade_company: "PSA" });
    const o = toApiQuery({ ...COLLECTION_DEFAULTS, worth_grading: "true", sort: "upside" }, "slabs", true);
    expect(o).not.toHaveProperty("grade_company");
    expect(o.worth_grading).toBe("");
  });
  it("the preset sets worth_grading and sort", () => {
    expect(BUILTIN_PRESETS.find((p) => p.name === "Worth grading")?.query).toEqual({ worth_grading: "true", sort: "upside" });
  });
});
