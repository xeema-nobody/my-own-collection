import type { InputHTMLAttributes, ReactNode } from "react";
import { parseEuros } from "../../lib/money";
import { Field, Input } from "./Field";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type" | "inputMode"> & {
  /** The text the user typed (euros, comma or dot); the form turns it into cents with `parseEuros` when it sends. */
  value: string;
  onChange: (text: string) => void;
  /** Visible label above the input (wraps it in a `Field`); leave out inside tables where `aria-label` names the field. */
  label?: ReactNode;
  fieldClassName?: string;
  hint?: ReactNode;
  error?: ReactNode;
  /** Shows a Clear button while there is text. */
  onClear?: () => void;
  /** Browser number input (type=number, step 0.01, min 0) instead of a text input with the decimal keypad. */
  numeric?: boolean;
};

/** An amount field in euros: label, optional hint and error, the same decimal handling everywhere. The label and `aria-label`
 *  are the caller's, so forms keep the exact names their tests and users know. */
export function MoneyInput({ label, fieldClassName, hint, error, onClear, numeric, value, onChange, ...rest }: Props) {
  const invalid = !numeric && value.trim() !== "" && parseEuros(value) === null;
  const input = <Input {...(numeric ? { type: "number", step: "0.01", min: "0" } : { inputMode: "decimal" as const })} aria-invalid={invalid || undefined}
    value={value} onChange={(e) => onChange(e.target.value)} {...rest} />;
  const field = label === undefined ? input : <Field label={label} className={fieldClassName}>{input}</Field>;
  if (!hint && !error && !(onClear && value)) return field;
  return <div>{field}
    {onClear && value && <button type="button" className="mt-1 text-xs text-muted underline" onClick={onClear}>Clear</button>}
    {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    {error && <p role="alert" className="mt-1 text-xs text-danger">{error}</p>}</div>;
}
