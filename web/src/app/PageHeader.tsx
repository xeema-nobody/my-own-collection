import { Fragment } from "react";
import { Link, useLocation } from "react-router-dom";
import { breadcrumbs, type NavFlags } from "./sections";

/** Breadcrumb above a detail page (card, deck); renders nothing elsewhere. No heading: each page keeps its own h1. */
export default function PageHeader({ flags }: { flags: NavFlags }) {
  const { pathname } = useLocation();
  const trail = breadcrumbs(pathname, flags);
  if (trail.length === 0) return null;
  return (
    <nav aria-label="Breadcrumb" className="mb-3 text-sm text-muted">
      <ol className="flex flex-wrap items-center gap-1">
        {trail.map((c, n) => (
          <Fragment key={c.label}>
            {n > 0 && <li aria-hidden="true">›</li>}
            <li>{c.to ? <Link to={c.to} className="hover:text-fg hover:underline">{c.label}</Link> : <span aria-current="page" className="text-fg">{c.label}</span>}</li>
          </Fragment>))}
      </ol>
    </nav>);
}
