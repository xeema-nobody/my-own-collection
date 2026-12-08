import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import PublishQueueView, { startVintedRun } from "./PublishQueue";

afterEach(() => vi.restoreAllMocks());
const e = (id: string, state: string, extra = {}) => ({ id, item_id: "s" + id, state, mode: "create", url: null, error: null, photos: 2, updated_at: "",
  payload: { title: "Card " + id, price: 300, currency: "EUR" }, ...extra });

it("lists every state with Cancel / Release / Retry and posts the action", async () => {
  const f = vi.fn(async (_u: string, init?: RequestInit) => ({ ok: true, status: 200, json: async () => (init?.method === "POST" ? {} : [e("1", "confirmed"), e("2", "publishing"), e("3", "failed", { error: "boom" }), e("4", "cancelled")]), text: async () => "{}" }));
  vi.stubGlobal("fetch", f);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><PublishQueueView /></QueryClientProvider>);
  expect(await screen.findByText(/Card 1/)).toBeTruthy();
  expect(screen.getByText("Cancelled")).toBeTruthy();
  expect(screen.getByText("boom")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await userEvent.click(screen.getByRole("button", { name: "Retry anyway" }));
  await waitFor(() => expect(f.mock.calls.some(([u, i]) => String(u).endsWith("/api/publish/queue/3/retry") && i?.method === "POST")).toBe(true));
  expect(screen.getByRole("button", { name: "Cancel" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Release" })).toBeTruthy();
});

function renderQueue(rows: unknown[]) {
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, json: async () => rows, text: async () => "{}" })));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><PublishQueueView /></QueryClientProvider>);
}

it("Publish waiting opens the Vinted create page with the extension hash", async () => {
  const open = vi.fn();
  vi.stubGlobal("open", open);
  renderQueue([e("1", "confirmed"), e("2", "confirmed"), e("3", "published")]);
  await userEvent.click(await screen.findByRole("button", { name: "Publish waiting (2)" }));
  expect(open).toHaveBeenCalledWith("https://www.vinted.nl/items/new#moc-publish", "_blank");
});

it("Publish waiting is disabled when nothing is waiting", async () => {
  renderQueue([e("1", "publishing"), e("2", "published")]);
  expect(((await screen.findByRole("button", { name: "Publish waiting" })) as HTMLButtonElement).disabled).toBe(true);
});

it("a stack with several copies in the queue labels each entry with its copy", async () => {
  renderQueue([e("1", "confirmed", { item_id: "s#1", stack_id: "s", copy: 1 }), e("2", "confirmed", { item_id: "s#2", stack_id: "s", copy: 2 }),
    e("3", "confirmed", { item_id: "t#1", stack_id: "t", copy: 1 })]);
  expect(await screen.findByText(/Copy 1 · Card 1/)).toBeTruthy();
  expect(screen.getByText(/Copy 2 · Card 2/)).toBeTruthy();
  expect(screen.getByText("Card 3 · €3.00")).toBeTruthy();       // single-copy stack: no label
});

it("Retry on a failed row warns first and sends nothing until confirmed; Back cancels", async () => {
  const f = vi.fn(async (_u: string, _i?: RequestInit) => ({ ok: true, status: 200, json: async () => [e("3", "failed", { error: "uploaded item not found on the profile page" })], text: async () => "{}" }));
  vi.stubGlobal("fetch", f);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><PublishQueueView /></QueryClientProvider>);
  await userEvent.click(await screen.findByRole("button", { name: "Retry" }));
  expect(screen.getByRole("alert").textContent).toMatch(/Check Vinted first.*second listing/);
  expect(f.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "POST")).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Back" }));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByRole("button", { name: "Retry" })).toBeTruthy();
  expect(f.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "POST")).toBe(false);
});

it("Mark as published posts the pasted item url as a published result, only for failed rows", async () => {
  const f = vi.fn(async (_u: string, init?: RequestInit) => ({ ok: true, status: 200, json: async () => (init?.method === "POST" ? {} : [e("1", "confirmed"), e("3", "failed")]), text: async () => "{}" }));
  vi.stubGlobal("fetch", f);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><PublishQueueView /></QueryClientProvider>);
  expect((await screen.findAllByRole("button", { name: "Mark as published" })).length).toBe(1);
  await userEvent.click(screen.getByRole("button", { name: "Mark as published" }));
  const save = screen.getByRole("button", { name: "Save as published" }) as HTMLButtonElement;
  expect(save.disabled).toBe(true);
  await userEvent.type(screen.getByLabelText("Vinted item url"), "https://example.com/items/1");
  expect(save.disabled).toBe(true);                                   // not a vinted.nl item url
  await userEvent.clear(screen.getByLabelText("Vinted item url"));
  const url = "https://www.vinted.nl/items/11087385581-imposter-professor-oak";
  await userEvent.type(screen.getByLabelText("Vinted item url"), url);
  await userEvent.click(save);
  await waitFor(() => {
    const c = f.mock.calls.find(([u, i]) => String(u).endsWith("/api/publish/queue/3/result") && i?.method === "POST");
    expect(c).toBeTruthy();
    expect(JSON.parse(String(c![1]!.body))).toEqual({ state: "published", url });
  });
});

it("shows the error text only on failed rows, not on removed ones", async () => {
  renderQueue([e("1", "removed", { error: "no redirect after Upload: old" }), e("2", "failed", { error: "boom" })]);
  expect(await screen.findByText("boom")).toBeTruthy();
  expect(screen.queryByText(/old/)).toBeNull();
});

it("a failed row whose error starts with 'after Upload:' shows the probably-live hint; other failures and states do not", async () => {
  renderQueue([e("1", "failed", { error: "after Upload: uploaded item not found on the profile page (overlay=0)" }), e("2", "failed", { error: "boom" }),
    e("3", "removed", { error: "after Upload: old" })]);
  expect(await screen.findAllByText(/Upload was clicked: probably live on Vinted/)).toHaveLength(1);
  expect(screen.getByText(/Retry creates a second listing\./)).toBeTruthy();
});

it("startVintedRun opens the hash url and reports a blocked window", () => {
  const open = vi.fn().mockReturnValueOnce({}).mockReturnValueOnce(null);
  vi.stubGlobal("open", open);
  expect(startVintedRun()).toBe(true);
  expect(startVintedRun()).toBe(false);
  expect(open).toHaveBeenCalledWith("https://www.vinted.nl/items/new#moc-publish", "_blank");
});

it("a republish row says republish; a failed one carries the Delete-was-clicked hint, a failed create after a republish the old-item note", async () => {
  renderQueue([e("1", "confirmed", { mode: "republish" }), e("2", "failed", { mode: "republish", error: "item still online" }),
    e("3", "failed", { mode: "create", republished_from: "https://www.vinted.nl/items/9-x", error: "after Upload: x" })]);
  expect(await screen.findByText(/Card 1 · .*· republish/)).toBeTruthy();
  expect(screen.getAllByText(/Delete was clicked: the old item may be gone/)).toHaveLength(1);
  expect(screen.getByText(/old Vinted item was deleted first/)).toBeTruthy();
});
