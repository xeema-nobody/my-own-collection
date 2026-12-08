/** Condition per copy: a copy's own override (`copy_conditions`, only sent when it differs) or the stack's condition. */
export const COPY_CONDITIONS = ["NM", "EX", "LP", "MP", "HP", "DMG"] as const;

export const copyCondition = (i: { condition?: string | null; copy_conditions?: Record<string, string> | null }, copy: number): string | undefined =>
  i.copy_conditions?.[String(copy)] ?? i.condition ?? undefined;

/** Text for the row / drawer header: "NM" or, when copies differ, "NM + EX" (copy order, each once). */
export function conditionText(i: { quantity: number; condition?: string | null; copy_conditions?: Record<string, string> | null }): string {
  const seen: string[] = [];
  for (let c = 1; c <= Math.max(i.quantity, 1); c++) { const v = copyCondition(i, c); if (v && !seen.includes(v)) seen.push(v); }
  return seen.join(" + ");
}
