import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import SalePanel, { SaleBadge } from "./SalePanel";
import RemoveStack from "./RemoveStack";

afterEach(() => vi.restoreAllMocks());
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
const ok = (body: unknown) => vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => body, text: async () => "{}" });

it("listing needs a price, sends cents and the platform", async () => {
  const f = ok({ id: "s1", sale: { status: "listed", listings: [] } });
  vi.stubGlobal("fetch", f);
  wrap(<SalePanel id="s1" sale={null} />);
  await userEvent.click(screen.getByRole("button", { name: "Edit listings" }));
  expect(screen.queryByRole("combobox", { name: "Sale status" })).toBeNull();   // no manual status: published = has a listing
  await userEvent.click(screen.getByRole("button", { name: "Add listing" }));
  expect((screen.getByRole("button", { name: "Save listings" }) as HTMLButtonElement).disabled).toBe(true);
  await userEvent.type(screen.getByLabelText("Asking price 1"), "12.5");
  await userEvent.click(screen.getByRole("button", { name: "Save listings" }));
  await waitFor(() => expect(f).toHaveBeenCalled());
  const [url, init] = f.mock.calls[0];
  expect(url).toContain("/api/collection/s1/sale");
  expect(init.method).toBe("PUT");
  expect(JSON.parse(init.body)).toMatchObject({ status: "listed", listings: [{ platform: "vinted", asking_price: 1250 }] });
});

it("badge shows published + platforms, or not published", () => {
  const { container, rerender } = render(<SaleBadge sale={{ status: "listed", listings: [{ platform: "vinted", asking_price: 100, currency: "EUR" }] }} />);
  expect(container.textContent).toContain("Published · Vinted");
  rerender(<SaleBadge sale={{ status: "none", listings: [] }} />);
  expect(container.textContent).toBe("Not published");
});

it("sold sends platform, fees and shipping in cents and shows the delist warning", async () => {
  const f = ok({ deleted: true, quantity: 0, removed: 1, realised: 400, delist: ["ebay"] });
  vi.stubGlobal("fetch", f);
  wrap(<RemoveStack id="s1" quantity={1} name="Mew" cost={500} />);
  await userEvent.click(screen.getByRole("button", { name: "Sell / remove" }));
  await userEvent.type(screen.getByLabelText("Sale price"), "10");
  await userEvent.type(screen.getByLabelText("Fees"), "0.8");
  await userEvent.type(screen.getByLabelText("Shipping paid"), "0.2");
  await userEvent.click(screen.getByRole("button", { name: "Mark sold" }));
  await waitFor(() => expect(screen.getByText(/Delist from: ebay/)).toBeTruthy());
  expect(JSON.parse(f.mock.calls[0][1].body)).toMatchObject({ price: 1000, fees: 80, shipping_paid: 20 });
});

const queueStub = (entries: unknown[]) => vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, json: async () => entries, text: async () => "[]" })));

it("Vinted block: Publish button when never published, opens the Publish table by id", async () => {
  queueStub([]);
  const onPublish = vi.fn();
  wrap(<SalePanel id="s1" sale={null} onPublish={onPublish} />);
  expect((await screen.findAllByText("Not published")).length).toBeGreaterThan(0);
  await userEvent.click(screen.getByRole("button", { name: "Publish on Vinted" }));
  expect(onPublish).toHaveBeenCalledWith("s1");
});

it("Vinted block: waiting item disables the button, listed stack offers Update with the link", async () => {
  queueStub([{ id: "q1", item_id: "s1", state: "confirmed", mode: "update", url: null, error: null, photos: 1, payload: {}, updated_at: "" }]);
  wrap(<SalePanel id="s1" sale={{ status: "listed", listings: [{ platform: "vinted", asking_price: 500, currency: "EUR", url: "https://www.vinted.nl/items/9-x" }] }} onPublish={() => {}} />);
  expect(await screen.findByText(/publishing starts in the Vinted tab/)).toBeTruthy();
  expect((screen.getByRole("button", { name: "Update on Vinted" }) as HTMLButtonElement).disabled).toBe(true);
  expect(screen.getByRole("link", { name: "Vinted item" }).getAttribute("href")).toBe("https://www.vinted.nl/items/9-x");
});

it("remove Vinted record asks first, then posts", async () => {
  const f = vi.fn().mockImplementation((url: string, init?: RequestInit) => Promise.resolve({ ok: true, status: 200, text: async () => "{}",
    json: async () => String(url).includes("/api/publish/queue") ? [{ id: "q1", item_id: "s1", state: "published", mode: "update", url: "https://www.vinted.nl/items/1-x", error: null, photos: 2, payload: {}, updated_at: "" }]
      : init?.method === "POST" ? { item_id: "s1", removed_entries: 1, dropped_listings: 0 } : {} }));
  vi.stubGlobal("fetch", f);
  wrap(<SalePanel id="s1" sale={{ status: "none", listings: [] }} onPublish={() => {}} />);
  await userEvent.click(await screen.findByRole("button", { name: "Remove Vinted record" }));
  expect(f.mock.calls.some(([u]) => String(u).includes("/remove"))).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Yes, remove" }));
  await waitFor(() => expect(f.mock.calls.some(([u, i]) => String(u).includes("/api/publish/stack/s1/remove") && i?.method === "POST")).toBe(true));
});

it("Publication block: a failed Vinted entry shows the hint and Mark as published, which posts the url as published", async () => {
  const entry = { id: "q9", item_id: "s1", state: "failed", mode: "create", url: null, error: "after Upload: uploaded item not found on the profile page", photos: 2, payload: {}, updated_at: "" };
  const f = vi.fn().mockImplementation((url: string, init?: RequestInit) => Promise.resolve({ ok: true, status: 200, text: async () => "{}",
    json: async () => init?.method === "POST" ? {} : String(url).includes("/api/publish/queue") ? [entry] : {} }));
  vi.stubGlobal("fetch", f);
  wrap(<SalePanel id="s1" sale={{ status: "none", listings: [] }} onPublish={() => {}} />);
  expect(await screen.findByText(/Upload was clicked: probably live on Vinted/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Mark as published" }));
  const url = "https://www.vinted.nl/items/11087738719-cleffa";
  await userEvent.type(screen.getByLabelText("Vinted item url"), url);
  await userEvent.click(screen.getByRole("button", { name: "Save as published" }));
  await waitFor(() => {
    const c = f.mock.calls.find(([u, i]) => String(u).endsWith("/api/publish/queue/q9/result") && i?.method === "POST");
    expect(c).toBeTruthy();
    expect(JSON.parse(String(c![1]!.body))).toEqual({ state: "published", url });
  });
});

it("Publication block: no Mark as published when the last entry is not failed", async () => {
  queueStub([{ id: "q1", item_id: "s1", state: "published", mode: "create", url: "https://www.vinted.nl/items/1-x", error: null, photos: 1, payload: {}, updated_at: "" }]);
  wrap(<SalePanel id="s1" sale={{ status: "none", listings: [] }} onPublish={() => {}} />);
  await screen.findByText("Published");
  expect(screen.queryByRole("button", { name: "Mark as published" })).toBeNull();
});

// ---- per-copy blocks (stack with several copies) ------------------------------------------------------------------
const TWO: Parameters<typeof SalePanel>[0]["sale"] = { status: "listed", copies: { "1": "listed", "2": "none" },
  listings: [{ platform: "vinted", asking_price: 1500, currency: "EUR", copy: 1, url: "https://www.vinted.nl/items/9-x" }] };

function routes(extra: (url: string, init?: RequestInit) => unknown = () => undefined) {
  const f = vi.fn(async (url: string, init?: RequestInit) => {
    const hit = extra(String(url), init);
    const body = hit !== undefined ? hit : String(url).includes("/photos") ? [{ id: "pa", copy: 1 }, { id: "pb", copy: 2 }, { id: "pc", copy: 2 }]
      : String(url).includes("/api/publish/queue") ? [] : {};
    return { ok: true, status: 200, json: async () => body, text: async () => "{}" };
  });
  vi.stubGlobal("fetch", f);
  return f;
}

it("several copies: one block each with its own status, listings and photos; single copy stays one block", async () => {
  routes();
  wrap(<SalePanel id="s1" sale={TWO} quantity={2} name="Mew" onPublish={() => {}} />);
  const c1 = screen.getByRole("region", { name: "Copy 1 sale" }), c2 = screen.getByRole("region", { name: "Copy 2 sale" });
  expect(c1.textContent).toContain("Published");
  expect(c1.textContent).toContain("Vinted · €15.00/ea");
  expect(c2.textContent).toContain("Not published");
  expect(c2.textContent).not.toContain("/ea");
  await waitFor(() => expect(c2.querySelectorAll("img")).toHaveLength(2));
  expect(c1.querySelectorAll("img")).toHaveLength(1);
});

it("copy 2 is saved on its own: the request carries copy 2 and only that block's listing", async () => {
  const f = routes();
  wrap(<SalePanel id="s1" sale={TWO} quantity={2} name="Mew" />);
  await userEvent.click(screen.getByRole("button", { name: "Edit listings copy 2" }));
  await userEvent.click(screen.getByRole("button", { name: "Add listing copy 2" }));
  await userEvent.type(screen.getByLabelText("Asking price 1 copy 2"), "9");
  await userEvent.click(screen.getByRole("button", { name: "Save listings copy 2" }));
  await waitFor(() => expect(f.mock.calls.some(([, i]) => i?.method === "PUT")).toBe(true));
  const [url, init] = f.mock.calls.find(([, i]) => i?.method === "PUT")!;
  expect(String(url)).toContain("/api/collection/s1/sale");
  expect(JSON.parse(String(init!.body))).toMatchObject({ copy: 2, status: "listed", listings: [{ platform: "vinted", asking_price: 900 }] });
});

it("each copy publishes on its own: the queue id is <stack>#<copy>", async () => {
  routes();
  const onPublish = vi.fn();
  wrap(<SalePanel id="s1" sale={TWO} quantity={2} name="Mew" onPublish={onPublish} />);
  await userEvent.click(await screen.findByRole("button", { name: "Publish on Vinted copy 2" }));
  expect(onPublish).toHaveBeenCalledWith("s1#2");
  await userEvent.click(screen.getByRole("button", { name: "Update on Vinted copy 1" }));
  expect(onPublish).toHaveBeenLastCalledWith("s1#1");
});

it("Sold on copy 1 sells exactly that copy and shows the delist notice for the stack", async () => {
  const f = routes((u, i) => i?.method === "POST" && u.endsWith("/remove") ? { deleted: false, quantity: 1, removed: 1, realised: 400, delist: ["ebay"] } : undefined);
  wrap(<SalePanel id="s1" sale={TWO} quantity={2} name="Mew" />);
  await userEvent.click(screen.getByRole("button", { name: "Sell / remove copy 1" }));
  expect(screen.queryByLabelText("Copies")).toBeNull();             // no copies field: it is one copy
  await userEvent.type(screen.getByLabelText("Sale price"), "10");
  await userEvent.click(screen.getByRole("button", { name: "Mark sold" }));
  await waitFor(() => expect(screen.getByText(/Delist from: ebay/)).toBeTruthy());
  const call = f.mock.calls.find(([u, i]) => String(u).endsWith("/api/collection/s1/remove") && i?.method === "POST")!;
  expect(JSON.parse(String(call[1]!.body))).toMatchObject({ quantity: 1, copy: 1, reason: "sold", price: 1000 });
});

it("badge shows the mix of copies", () => {
  const { container } = render(<SaleBadge sale={TWO} quantity={2} />);
  expect(container.textContent).toBe("1 of 2 published · Vinted");
});

it("Vinted block: a waiting republish says the old item is deleted then published again", async () => {
  queueStub([{ id: "q1", item_id: "s1", state: "confirmed", mode: "republish", url: null, error: null, photos: 1, payload: {}, updated_at: "" }]);
  wrap(<SalePanel id="s1" sale={{ status: "listed", listings: [{ platform: "vinted", asking_price: 500, currency: "EUR", url: "https://www.vinted.nl/items/9-x" }] }} onPublish={() => {}} />);
  expect(await screen.findByText(/old Vinted item is deleted, then published again/)).toBeTruthy();
});

it("each copy has its own condition select; changing one calls the copy condition route", async () => {
  const f = routes((url, init) => (url.endsWith("/copies/2/condition") ? { id: "s1", copy_conditions: { "2": "EX" } } : undefined));
  wrap(<SalePanel id="s1" sale={TWO} quantity={2} name="Mew" conditions={{ condition: "NM", copy_conditions: { "2": "LP" } }} />);
  expect(screen.getByRole("combobox", { name: "Condition copy 1" }).textContent).toBe("NM");
  expect(screen.getByRole("combobox", { name: "Condition copy 2" }).textContent).toBe("LP");
  await userEvent.click(screen.getByRole("combobox", { name: "Condition copy 2" }));
  await userEvent.click(await screen.findByRole("option", { name: "EX" }));
  await waitFor(() => expect(f.mock.calls.some(([u, i]) => String(u).endsWith("/api/collection/s1/copies/2/condition") && (i as RequestInit).method === "PUT" && String((i as RequestInit).body).includes('"EX"'))).toBe(true));
});
