import { Suspense, type ReactElement } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { render } from "@testing-library/react";
import { vi } from "vitest";

export function renderPage(ui: ReactElement, route = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter initialEntries={[route]}><Suspense fallback={null}>{ui}</Suspense></MemoryRouter></QueryClientProvider>);
}

/** Answers for the polls every page shell makes; used only when the test has no route for the request (a test's own route always wins). */
export const DEFAULT_ROUTES: Record<string, unknown> = {
  "/api/dashboard/history": [], "/api/admin/jobs": [], "/api/alerts/unread-count": { count: 0 }, "/api/admin/fetcher-status": { up: false },
};

type Reply = unknown | ((init?: RequestInit) => unknown);
/** Mock `fetch`: routes keyed by "METHOD /path-prefix" or "/path-prefix"; value is JSON, `{status, body}` or a function. */
export function mockApi(routes: Record<string, Reply | { status: number; body?: unknown }>) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    const method = init?.method ?? "GET";
    const find = (table: Record<string, unknown>) => Object.keys(table).sort((a, b) => b.length - a.length)
      .find((k) => { const [m, p] = k.includes(" ") ? k.split(" ") : ["GET", k]; return m === method && url.pathname.startsWith(p); });
    const key = find(routes);
    const dflt = key ? undefined : find(DEFAULT_ROUTES);
    if (!key && !dflt) return new Response(JSON.stringify({ detail: `unmocked ${method} ${url.pathname}` }), { status: 599 });
    let r: any = key ? routes[key] : DEFAULT_ROUTES[dflt!];
    if (typeof r === "function") r = r(init);
    const isErr = r && typeof r === "object" && "status" in r && typeof r.status === "number";
    return new Response(isErr && r.status === 204 ? null : JSON.stringify(isErr ? r.body ?? {} : r), { status: isErr ? r.status : 200 });
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
