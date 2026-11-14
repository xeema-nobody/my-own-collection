import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import DeckData from "./DeckData";

let calls: string[] = [];
beforeEach(() => {
  calls = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? "GET"} ${url}`);
    const body = init?.method === "POST" ? { started: true } : { missing: { deck: 900, collection: 0, all: 5000 }, last: null };
    return new Response(JSON.stringify(body), { status: init?.method === "POST" ? 202 : 200, headers: { "content-type": "application/json" } });
  }));
});

const mount = (jobs: any[] = []) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
  <DeckData jobs={{ data: jobs } as any} /></QueryClientProvider>);

describe("DeckData", () => {
  it("shows missing counts and starts the deck scope", async () => {
    mount();
    expect(await screen.findByText("Deck cards: 900 missing")).toBeTruthy();
    expect(screen.getByText("Collection: complete")).toBeTruthy();
    await userEvent.click(screen.getByText("Fetch for deck cards"));
    await waitFor(() => expect(calls.some((c) => c.startsWith("POST") && c.endsWith("/api/admin/catalog/enrich?scope=deck"))).toBe(true));
  });

  it("disables the buttons while the job runs", async () => {
    mount([{ type: "catalog_enrich", status: "running" }]);
    await screen.findByText("Deck cards: 900 missing");
    expect((screen.getAllByText("Fetching…")[0] as HTMLButtonElement).disabled).toBe(true);
  });
});
