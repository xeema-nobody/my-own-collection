import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import PopFetch from "./PopFetch";

function mock(current: any) {
  const calls: { url: string; body?: any }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: any) => {
    calls.push({ url, body: init?.body ? JSON.parse(init.body) : undefined });
    const json = url.endsWith("/pop-graders") ? [{ grader: "CGC", via: "fetcher", label: "CGC" }, { grader: "PSA", via: "extension", label: "PSA" }]
      : url.endsWith("/pop-fetch/current") ? current : { started: true, ok: true, confirmed: true, url: "u" };
    return new Response(JSON.stringify(json), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return calls;
}
const renderIt = (sets: string[] = []) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><PopFetch pickedSets={sets} /></QueryClientProvider>);

describe("PopFetch (Step 15C)", () => {
  it("lists only fetcher graders and starts the fetch for the owned sets", async () => {
    const calls = mock(null);
    renderIt();
    const btn = await screen.findByRole("button", { name: "Fetch CGC population" });
    expect(screen.queryByText("PSA")).toBeNull();
    await userEvent.click(btn);
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/pop-fetch") && c.body)?.body).toEqual({ grader: "CGC", scope: "owned", set_ids: [] }));
  });
  it("shows the result line and lets the user confirm an ambiguous set page", async () => {
    const calls = mock({ status: "partial", stats: { grader: "CGC", sets_total: 2, sets_done: 1, current: null, cards_updated: 12, unmatched_n: 1,
      unmatched: [{ set: "Base", id: "x", name: "Mew", number: "1", reason: "ambiguous" }], errors: [], summary: "CGC: 1 of 2 sets, 12 cards updated, 1 not matched",
      needs_confirm: [{ set_id: "sv3pt5", name: "151", candidates: [{ name: "151 - MEW EN - English", url: "https://www.cgccards.com/x/1/" }] }] } });
    renderIt();
    expect(await screen.findByTestId("pop-summary")).toHaveTextContent("12 cards updated");
    await userEvent.click(screen.getByRole("button", { name: "151 - MEW EN - English" }));
    await waitFor(() => expect(calls.find((c) => c.url.endsWith("/pop-sets"))?.body).toEqual({ grader: "CGC", set_id: "sv3pt5", url: "https://www.cgccards.com/x/1/" }));
    expect(screen.getByText("1 cards not matched")).toBeInTheDocument();
  });
});
