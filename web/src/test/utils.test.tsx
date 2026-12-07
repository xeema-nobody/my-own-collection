import { describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import { lazy } from "react";
import { DEFAULT_ROUTES, mockApi, renderPage } from "./utils";

const get = async (path: string) => { const r = await fetch(`http://x${path}`); return [r.status, await r.json()] as const; };

describe("test utils (Step 20A)", () => {
  it("answers the shell polls without a route", async () => {
    mockApi({});
    expect(await get("/api/admin/jobs")).toEqual([200, []]);
    expect(await get("/api/alerts/unread-count")).toEqual([200, { count: 0 }]);
    expect(await get("/api/admin/fetcher-status")).toEqual([200, { up: false }]);
    expect(await get("/api/dashboard/history?days=30")).toEqual([200, []]);
  });
  it("a route of the test wins over the default, and other paths stay unmocked", async () => {
    mockApi({ "/api/alerts/unread-count": { count: 7 }, "/api/admin": { any: 1 } });
    expect(await get("/api/alerts/unread-count")).toEqual([200, { count: 7 }]);
    expect(await get("/api/admin/jobs")).toEqual([200, { any: 1 }]); // a broader route of the test still beats the default
    mockApi({});
    expect((await get("/api/other"))[0]).toBe(599);
    expect(Object.keys(DEFAULT_ROUTES)).toHaveLength(4);
  });
  it("renderPage waits for lazy pages", async () => {
    const Lazy = lazy(async () => ({ default: () => <p>lazy page</p> }));
    renderPage(<Lazy />);
    expect(await screen.findByText("lazy page")).toBeInTheDocument();
  });
});
