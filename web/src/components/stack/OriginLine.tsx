import { Link } from "react-router-dom";
import { money, type OriginRef } from "../../lib/api";
import { StackSection } from "./StackSection";

const WHAT = { opening: "opening of", bundle: "bundle" } as const;

/** Which copies of a stack came from an opened box or a bundle, with a link to their ledger line. Shown only when there are origins. */
export default function OriginLine({ origins, quantity }: { origins?: OriginRef[]; quantity: number }) {
  if (!origins || origins.length === 0) return null;
  const tracked = origins.reduce((n, o) => n + o.quantity, 0);
  return (
    <StackSection label="Origin" title="Where these copies came from">
      <ul className="space-y-0.5 text-sm">
        {origins.map((o) => (
          <li key={`${o.kind}:${o.id}`}>
            <span className="num">{o.quantity}×</span> from {WHAT[o.kind]}{" "}
            <Link className="text-accent hover:underline" to={`/trade/ledger?kind=${o.kind}&line=${o.kind}:${encodeURIComponent(o.id)}`}>{o.label ?? o.id}</Link>
            {o.cost != null && <span className="text-muted"> (cost {money(o.cost, o.currency)})</span>}
          </li>))}
      </ul>
      {tracked < quantity && <p className="mt-1 text-xs text-muted">{quantity - tracked} other cop{quantity - tracked === 1 ? "y" : "ies"} without a record. When copies leave, the ones without a record go first, so a recovery is never claimed that cannot be proved.</p>}
    </StackSection>);
}
