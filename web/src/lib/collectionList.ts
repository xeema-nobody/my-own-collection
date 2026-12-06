// Collection list: URL params, mapping to the API, built-in presets. Shared by the page and its tests.
export const COLLECTION_DEFAULTS = {
  q: "", set: "", rarity: "", type: "", language: "", condition: "", grader: "", grade: "", acquisition: "",
  price_min: "", price_max: "", pl: "", sale: "", platform: "", has_photos: "", needs_price: "", stale: "", cost_missing: "",
  place: "", in_own: "", worth_grading: "", grade_company: "", grading_fee: "", group: "", ownership: "selling", sort: "added", order: "", page: "1", size: "50",
};
export type CollectionParams = typeof COLLECTION_DEFAULTS;
export const FILTER_KEYS = ["q", "set", "rarity", "type", "language", "condition", "grader", "grade", "acquisition",
  "price_min", "price_max", "pl", "sale", "platform", "has_photos", "needs_price", "stale", "cost_missing", "place", "in_own", "worth_grading"] as const;
/** What a saved preset covers: the filters plus the sort. */
export const PRESET_KEYS = [...FILTER_KEYS, "sort", "order"] as const;
export const DEFAULT_DESC = ["added", "value", "cost", "pl", "qty", "updated", "fetched", "listed", "upside", "published"];

export const SORT_OPTIONS = [
  { value: "added", label: "Date added" }, { value: "value", label: "Value" }, { value: "cost", label: "Cost" },
  { value: "pl", label: "P/L" }, { value: "name", label: "Name" }, { value: "set", label: "Set" },
  { value: "qty", label: "Quantity" }, { value: "updated", label: "Last price update" },
  { value: "published", label: "Published" }, { value: "asking", label: "Asking value" }, { value: "listed", label: "Listing date" }, { value: "place", label: "Place" },
];
/** Only offered on Singles (Step 11). */
export const UPSIDE_SORT = { value: "upside", label: "Net if graded (9)" };
export const GRADERS = ["PSA", "BGS", "CGC"] as const;

/** Euros typed in the URL/UI ("1.5") -> integer cents string; "" when empty or invalid. */
export const eurosToCentsParam = (v: string): string => {
  const n = Number(v.trim().replace(",", "."));
  return v.trim() !== "" && Number.isFinite(n) && n >= 0 ? String(Math.round(n * 100)) : "";
};

/** `columns` = the grading columns are on. Grading params are sent only on Singles and only when the columns are on or
 * the worth-grading filter / upside sort needs the projection; otherwise the request is exactly the old one. */
export function toApiQuery(f: CollectionParams, kind = "singles", columns = false) {
  const { size, price_min, price_max, group, grade_company, grading_fee, ...rest } = f;
  const grading = kind === "singles" && (columns || f.worth_grading !== "" || f.sort === "upside")
    ? { grade_company: grade_company || "PSA", grading_fee: eurosToCentsParam(grading_fee) } : {};
  if (kind !== "singles") rest.worth_grading = "";
  // grouping by place needs the list in place order; the heading rows are drawn by the page
  return { ...rest, ...grading, kind, ...(group === "place" ? { sort: "place", order: "asc" } : {}), price_min: eurosToCentsParam(price_min), price_max: eurosToCentsParam(price_max), page_size: size };
}

export const activeFilterCount = (f: CollectionParams) => FILTER_KEYS.filter((k) => f[k] !== "").length;

export type BuiltinPreset = { name: string; query: Record<string, string> };
export const BUILTIN_PRESETS: BuiltinPreset[] = [
  { name: "Cheap bulk < €1", query: { price_max: "1", sort: "qty" } },
  { name: "Needs price", query: { needs_price: "true" } },
  { name: "Price stale", query: { stale: "true" } },
  { name: "No cost", query: { cost_missing: "true" } },
  { name: "Not published", query: { sale: "none" } },
  { name: "Published", query: { sale: "listed", sort: "listed" } },
  { name: "Worth grading", query: { worth_grading: "true", sort: "upside" } },
  { name: "Losing money", query: { pl: "negative", sort: "pl", order: "asc" } },
];
