/** One label map for card variants (Step 16B). Canonical keys match the backend (`app/services/variants.py`);
 *  catalog sources spell some differently, `reverse` folds onto `reverseHolofoil`. Nothing else hard-codes labels. */
export const VARIANT_LABEL: Record<string, string> = {
  normal: "Normal", holofoil: "Holo", reverseHolofoil: "Reverse Holo", pokeBall: "Poké Ball", masterBall: "Master Ball", energy: "Energy",
  foil: "Foil", etched: "Etched foil", "1stEditionHolofoil": "1st Edition holo", "1stEditionNormal": "1st Edition", unlimitedHolofoil: "Unlimited holo",
};
const ALIAS: Record<string, string> = { reverse: "reverseHolofoil" };

export const canonicalVariant = (v?: string | null) => (v ? ALIAS[v] ?? v : null);
export const variantLabel = (v?: string | null) => (v ? VARIANT_LABEL[canonicalVariant(v)!] ?? v : "Normal");
/** Label for tables: nothing for the plain print. */
export const variantTag = (v?: string | null) => (!v || canonicalVariant(v) === "normal" ? "" : variantLabel(v));
