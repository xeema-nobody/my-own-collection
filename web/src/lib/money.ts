/** Euros typed by the user -> integer cents. Comma or dot; null when empty, not a number or negative (never 0 for "nothing typed").
 * `positive: true` also rejects 0. */
export function parseEuros(text: string, opts: { positive?: boolean } = {}): number | null {
  const t = text.trim().replace(",", ".");
  if (t === "") return null;
  const n = Number(t);
  if (!Number.isFinite(n) || n < 0 || (opts.positive && n === 0)) return null;
  const c = Math.round(Number((n * 100).toPrecision(15)));
  return opts.positive && c === 0 ? null : c;
}

/** Cents -> text for an input field ("12.50"), "" when missing. */
export const centsToInput = (c: number | null | undefined): string => (c == null ? "" : (c / 100).toFixed(2));
