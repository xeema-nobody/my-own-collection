import { useState, type FormEvent, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { cx } from "../components/ui";
import FetcherBadge from "../components/FetcherBadge";
import ThemeToggle from "../components/ThemeToggle";
import GameSelect from "../components/GameSelect";
import AddMenu from "./AddMenu";
import JobsPill from "./JobsPill";
import PageHeader from "./PageHeader";
import { activeTab, sectionOf, visibleSections, type NavFlags } from "./sections";

const barLink = (active: boolean) =>
  cx("rounded px-3 py-1.5 text-sm font-medium transition", active ? "bg-accent/15 text-accent" : "text-muted hover:bg-surface-2 hover:text-fg");

function AlertsBell() {
  const unread = useQuery({ queryKey: ["alerts", "unread"], queryFn: api.alertUnread, refetchInterval: 60_000, refetchIntervalInBackground: false });
  const n = unread.data?.count ?? 0;
  return (
    <NavLink to="/alerts" aria-label={n > 0 ? `Alerts, ${n} unread` : "Alerts"} title="Alerts" className={({ isActive }) => cx("relative rounded p-1.5 transition", isActive ? "bg-accent/15 text-accent" : "text-muted hover:bg-surface-2 hover:text-fg")}>
      <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
      {n > 0 && <span className="num absolute -right-1 -top-1 rounded-full bg-danger px-1.5 text-xs text-white" aria-hidden="true">{n}</span>}
    </NavLink>
  );
}

function HeaderSearch() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const go = (e: FormEvent) => { e.preventDefault(); const t = q.trim(); nav(t ? `/catalog?q=${encodeURIComponent(t)}` : "/catalog"); setQ(""); };
  return (
    <form role="search" onSubmit={go} className="hidden sm:block">
      <input type="search" aria-label="Search the catalog" placeholder="Search cards…" value={q} onChange={(e) => setQ(e.target.value)}
        className="h-8 w-44 rounded-md border border-line bg-surface px-2.5 text-sm text-fg placeholder:text-muted focus:border-accent focus:outline-none" />
    </form>
  );
}

/** Header (sections, search, utility area), the tab row of the active section, and the page container. */
export default function AppShell({ flags, children }: { flags: NavFlags; children: ReactNode }) {
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const sections = visibleSections(flags);
  const section = sectionOf(pathname);
  const tabs = section?.children?.filter((c) => !c.visible || c.visible(flags)) ?? [];
  const tab = section ? activeTab(section, pathname) : undefined;
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-40 border-b border-line bg-bg/85 backdrop-blur">
        <nav aria-label="Sections" className="mx-auto flex max-w-[1800px] items-center gap-1 px-6 py-2">
          <Link to="/" className="mr-4 text-base font-semibold tracking-tight">My Collection</Link>
          <button type="button" className="rounded px-2 py-1 text-sm text-muted md:hidden" aria-expanded={open} aria-label="Menu" onClick={() => setOpen((o) => !o)}>☰</button>
          <div className={cx("items-center gap-1 md:flex", open ? "absolute left-0 top-full flex w-full flex-col items-stretch border-b border-line bg-bg p-2" : "hidden")}>
            {sections.map((s) => <Link key={s.id} to={s.path} onClick={() => setOpen(false)} className={barLink(section?.id === s.id)} aria-current={section?.id === s.id ? "page" : undefined}>{s.label}</Link>)}
          </div>
          <div className="ml-auto flex items-center gap-3"><HeaderSearch /><AddMenu /><GameSelect /><JobsPill /><FetcherBadge /><AlertsBell />
            <NavLink to="/settings" className={({ isActive }) => barLink(isActive)}>Settings</NavLink><ThemeToggle /></div>
        </nav>
        {tabs.length > 0 && (
          <nav aria-label={`${section!.label} pages`} className="mx-auto flex max-w-[1800px] gap-1 overflow-x-auto px-6 pb-2">
            {tabs.map((t) => <Link key={t.path} to={t.path} className={barLink(tab?.path === t.path)} aria-current={tab?.path === t.path ? "page" : undefined}>{t.label}</Link>)}
          </nav>
        )}
      </header>
      <div className="mx-auto max-w-[1800px] px-6 py-6"><PageHeader flags={flags} />{children}</div>
    </div>
  );
}
