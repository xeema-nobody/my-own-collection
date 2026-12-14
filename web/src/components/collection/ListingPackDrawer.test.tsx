import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import ListingPackDrawer from "./ListingPackDrawer";

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); localStorage.clear(); });
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{ui}</QueryClientProvider>);

const PACK = { platform: "vinted", strategy: "market", pct: 5, missing: [], items: [
  { item_id: "s1", card_id: "pokemon:a-1", title: "Charizard - Base 4 - Near Mint", description: "Charizard\nCondition: Near Mint", price: 1250, currency: "EUR", quantity: 1, photos: ["p1"], warnings: [], slab: false, vinted_condition: "Very good", vinted_parcel: "small", vinted_url: null,
    sale: { status: "listed", listings: [{ platform: "ebay", asking_price: 2000, currency: "EUR" }] } },
  { item_id: "s2", card_id: "pokemon:a-2", title: "Mew", description: "Mew", price: null, currency: "EUR", quantity: 1, photos: [], warnings: ["needs price: no market price for this stack", "no photos"], slab: true, vinted_condition: "New without tags", vinted_parcel: "medium", vinted_url: null }] };

function stub() {
  const f = vi.fn(async (url: string, _init?: RequestInit) => ({ ok: true, status: 200, json: async () => (String(url).includes("listing-pack") ? PACK : String(url).includes("/api/publish/queue") ? [] : String(url).includes("/api/publish/confirm") ? { queued: 1, failed: 0, results: [{ item_id: "s1", ok: true }] } : { id: "s1", sale: {} }), text: async () => "{}" }));
  vi.stubGlobal("fetch", f);
  return f;
}

it("shows the pack with warnings and an empty price for an unpriced stack", async () => {
  stub();
  wrap(<ListingPackDrawer ids={["s1", "s2"]} open onClose={() => {}} />);
  expect(await screen.findByDisplayValue("Charizard - Base 4 - Near Mint")).toBeTruthy();
  expect((screen.getByLabelText("Price 1") as HTMLInputElement).value).toBe("12.50");
  expect((screen.getByLabelText("Price 2") as HTMLInputElement).value).toBe("");
  expect(screen.getByText(/needs price/)).toBeTruthy();
});

it("Mark as Listed sends the edited price in cents, keeps other platforms, skips the unpriced stack", async () => {
  const f = stub();
  wrap(<ListingPackDrawer ids={["s1", "s2"]} open onClose={() => {}} />);
  const price = await screen.findByLabelText("Price 1");
  await userEvent.clear(price);
  await userEvent.type(price, "11.9");
  await userEvent.click(screen.getByRole("button", { name: /Mark as Listed on Vinted/ }));
  await waitFor(() => expect(screen.getByText(/Marked 1 stack/)).toBeTruthy());
  const puts = f.mock.calls.filter(([, i]) => i?.method === "PUT");
  expect(puts).toHaveLength(1);
  expect(puts[0][0]).toContain("/api/collection/s1/sale");
  const body = JSON.parse(String(puts[0][1]!.body));
  expect(body.status).toBe("listed");
  expect(body.listings).toMatchObject([{ platform: "ebay", asking_price: 2000 }, { platform: "vinted", asking_price: 1190 }]);
});

it("Confirm publish sends the edited row (price cents, condition, parcel) and only for a priced stack with photos", async () => {
  const f = stub();
  wrap(<ListingPackDrawer ids={["s1", "s2"]} open onClose={() => {}} />);
  await screen.findByLabelText("Price 1");
  const buttons = screen.getAllByRole("button", { name: /Confirm publish on Vinted/ });
  expect((buttons[1] as HTMLButtonElement).disabled).toBe(true);  // s2: no price, no photos
  expect((screen.getByLabelText("Condition 2") as HTMLElement).textContent).toContain("New without tags");
  const price = screen.getByLabelText("Price 1");
  await userEvent.clear(price);
  await userEvent.type(price, "9.5");
  await userEvent.click(buttons[0]);
  await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("/api/publish/confirm"))).toBe(true));
  const call = f.mock.calls.find(([u]) => String(u).includes("/api/publish/confirm"))!;
  expect(JSON.parse(String(call[1]!.body)).items).toMatchObject([{ item_id: "s1", price: 950, condition: "Very good", parcel: "small" }]);
});

it("shows the market price as a suggestion when the stored price differs and Use market price applies it", async () => {
  const pack = { ...PACK, items: [{ ...PACK.items[0], price: 1000, market_price: 1250, stored: { title: "T", description: "D", condition: "Good", parcel: "small", price: 1000 }, vinted_url: "https://www.vinted.nl/items/1-x" }] };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, status: 200, json: async () => (String(url).includes("listing-pack") ? pack : []), text: async () => "{}" })));
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  expect((await screen.findByLabelText("Price 1") as HTMLInputElement).value).toBe("10.00");
  expect(screen.getByText(/Market suggests/)).toBeTruthy();
  expect(screen.getByText(/Prefilled from what you last published/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Use market price" }));
  expect((screen.getByLabelText("Price 1") as HTMLInputElement).value).toBe("12.50");
  expect(screen.getByRole("button", { name: "Confirm update on Vinted" })).toBeTruthy();
});

it("an already queued card shows the queued note and price, not the stored-prefill note", async () => {
  const pack = { ...PACK, items: [{ ...PACK.items[0], price: 450, market_price: 1250, queued: true, stored: { title: "T", description: "D", condition: "Good", parcel: "small", price: 450 } }] };
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, status: 200, json: async () => (String(url).includes("listing-pack") ? pack : []), text: async () => "{}" })));
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  expect((await screen.findByLabelText("Price 1") as HTMLInputElement).value).toBe("4.50");
  expect(screen.getByText(/Already queued/)).toBeTruthy();
  expect(screen.queryByText(/Prefilled from what you last published/)).toBeNull();
});

it("a per-copy row saves only that copy's listing (the request carries copy)", async () => {
  const pack = { ...PACK, items: [
    { ...PACK.items[0], item_id: "s1#1", stack_id: "s1", copy: 1, quantity: 2, sale: { status: "listed", copies: { "1": "listed", "2": "listed" }, listings: [
      { platform: "ebay", asking_price: 2000, currency: "EUR", copy: 1 }, { platform: "ebay", asking_price: 1800, currency: "EUR", copy: 2 }] } },
    { ...PACK.items[0], item_id: "s1#2", stack_id: "s1", copy: 2, quantity: 2, price: 900, photos: ["p2"] }] };
  const f = vi.fn(async (url: string, _init?: RequestInit) => ({ ok: true, status: 200, text: async () => "{}",
    json: async () => (String(url).includes("listing-pack") ? pack : String(url).includes("/api/publish/queue") ? [] : { id: "s1", sale: {} }) }));
  vi.stubGlobal("fetch", f);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  expect(await screen.findByText(/Copy 1 of 2/)).toBeTruthy();
  expect(screen.getByText(/Copy 2 of 2/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: /Mark as Listed on Vinted/ }));
  await waitFor(() => expect(f.mock.calls.filter(([, i]) => i?.method === "PUT")).toHaveLength(2));
  const bodies = f.mock.calls.filter(([, i]) => i?.method === "PUT").map(([u, i]) => [String(u), JSON.parse(String(i!.body))]);
  expect(bodies[0][0]).toContain("/api/collection/s1/sale");
  expect(bodies[0][1]).toMatchObject({ copy: 1, status: "listed" });
  expect(bodies[0][1].listings.map((l: { platform: string; asking_price: number }) => [l.platform, l.asking_price])).toEqual([["ebay", 2000], ["vinted", 1250]]);   // copy 2's ebay listing is not sent
  expect(bodies[1][1]).toMatchObject({ copy: 2, listings: [{ platform: "vinted", asking_price: 900 }] });
});

const URL_ = "https://www.vinted.nl/items/new#moc-publish";
function stubQ(queue: unknown[], confirmRes: unknown = { queued: 1, failed: 0, results: [{ item_id: "s1", ok: true }] }) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => ({ ok: true, status: 200, text: async () => "{}",
    json: async () => (String(url).includes("listing-pack") ? PACK : String(url).includes("/api/publish/queue") ? queue : String(url).includes("/api/publish/confirm") ? confirmRes : {}) })));
}
const confirmFirst = async () => { await screen.findByLabelText("Price 1"); await userEvent.click(screen.getAllByRole("button", { name: /Confirm publish on Vinted/ })[0]); };

it("opens the Vinted publish tab after a successful confirm", async () => {
  const open = vi.fn(() => ({})); vi.stubGlobal("open", open); stubQ([]);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await confirmFirst();
  await waitFor(() => expect(open).toHaveBeenCalledWith(URL_, "_blank"));
});

it("does not open a tab when the row was refused", async () => {
  const open = vi.fn(() => ({})); vi.stubGlobal("open", open);
  stubQ([], { queued: 0, failed: 1, results: [{ item_id: "s1", ok: false, error: "stack was sold" }] });
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await confirmFirst();
  expect(await screen.findByText("stack was sold")).toBeTruthy();
  expect(open).not.toHaveBeenCalled();
});

it("does not open a tab when Start publishing right away is off", async () => {
  const open = vi.fn(() => ({})); vi.stubGlobal("open", open); stubQ([]);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await userEvent.click(await screen.findByRole("checkbox", { name: /Start publishing right away/ }));
  expect(localStorage.getItem("moc.publish.autostart")).toBe("0");
  await confirmFirst();
  await waitFor(() => expect(screen.getByText(/Dry run/)).toBeTruthy());
  expect(open).not.toHaveBeenCalled();
});

it("does not open a second tab while an entry is publishing", async () => {
  const open = vi.fn(() => ({})); vi.stubGlobal("open", open);
  stubQ([{ id: "q9", item_id: "other", stack_id: "other", state: "publishing", mode: "create", url: null, error: null, photos: 1, payload: { title: "X", price: 100, currency: "EUR" }, updated_at: "" }]);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await screen.findByText(/Claude is publishing|Publishing/);
  await confirmFirst();
  await waitFor(() => expect(screen.getAllByRole("button", { name: /Confirm publish on Vinted/ })[0]).toBeTruthy());
  expect(open).not.toHaveBeenCalled();
});

it("shows the Publish waiting hint when the browser blocks the tab", async () => {
  vi.stubGlobal("open", vi.fn(() => null)); stubQ([]);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await confirmFirst();
  expect(await screen.findByText(/blocked the Vinted tab/)).toBeTruthy();
});

// --- Step 21: republish ---
const OLD_URL = "https://www.vinted.nl/items/9-old";
const LINKED = { ...PACK, items: [{ ...PACK.items[0], vinted_url: OLD_URL, sale: { status: "listed", listings: [{ platform: "vinted", asking_price: 1250, currency: "EUR", url: OLD_URL, listed_at: "2020-01-01" }] } }] };
function stubLinked(queue: unknown[] = []) {
  const f = vi.fn(async (url: string) => ({ ok: true, status: 200, text: async () => "{}",
    json: async () => (String(url).includes("listing-pack") ? LINKED : String(url).includes("/api/publish/queue") ? queue : String(url).includes("/api/publish/confirm") ? { queued: 1, failed: 0, results: [{ item_id: "s1", ok: true }] } : {}) }));
  vi.stubGlobal("fetch", f);
  vi.stubGlobal("open", vi.fn(() => ({})));
  return f;
}
const confirmBody = (f: ReturnType<typeof vi.fn>) => JSON.parse(String((f.mock.calls.find(([u]) => String(u).includes("/api/publish/confirm"))![1] as RequestInit).body)).items[0];

it("a stack with a Vinted link offers update and republish; update sends no republish flag", async () => {
  const f = stubLinked();
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await screen.findByLabelText("Price 1");
  expect(screen.getByRole("button", { name: "Confirm republish on Vinted" })).toBeTruthy();
  expect(screen.getByText(/Republish deletes the Vinted item and publishes it again at the top/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Confirm update on Vinted" }));
  await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("/api/publish/confirm"))).toBe(true));
  expect(confirmBody(f).republish).toBeUndefined();
});

it("Confirm republish sends republish: true with the edited row", async () => {
  const f = stubLinked();
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await screen.findByLabelText("Price 1");
  await userEvent.click(screen.getByRole("button", { name: "Confirm republish on Vinted" }));
  await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("/api/publish/confirm"))).toBe(true));
  expect(confirmBody(f)).toMatchObject({ item_id: "s1", price: 1250, republish: true });
});

it("a stack without a Vinted link has no republish button", async () => {
  stub();
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await screen.findByLabelText("Price 1");
  expect(screen.queryByRole("button", { name: /republish/i })).toBeNull();
});

it("warns when the item was published less than 24 h ago, not when it is older", async () => {
  const fresh = { id: "q0", item_id: "s1", stack_id: "s1", copy: null, state: "published", mode: "create", url: OLD_URL, error: null, photos: 1, payload: {}, updated_at: new Date().toISOString() };
  stubLinked([fresh]);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  expect(await screen.findByText(/Published less than 24 h ago/)).toBeTruthy();
});

it("no young warning for an old listing", async () => {
  stubLinked([]);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await screen.findByLabelText("Price 1");
  expect(screen.queryByText(/Published less than 24 h ago/)).toBeNull();
});

it("a queued republish shows the republish status text instead of the buttons", async () => {
  const q = { id: "q1", item_id: "s1", stack_id: "s1", copy: null, state: "confirmed", mode: "republish", url: OLD_URL, error: null, photos: 1, payload: { title: "T", price: 1250, currency: "EUR" }, updated_at: "" };
  stubLinked([q]);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  expect((await screen.findAllByText(/old Vinted item is deleted, then published again/)).length).toBeGreaterThan(0);
  expect(screen.queryByRole("button", { name: "Confirm republish on Vinted" })).toBeNull();
});

it("the tab still opens after a republish confirm and a blocked window shows the hint", async () => {
  const f = stubLinked();
  const open = vi.fn(() => null); vi.stubGlobal("open", open);
  wrap(<ListingPackDrawer ids={["s1"]} open onClose={() => {}} />);
  await screen.findByLabelText("Price 1");
  await userEvent.click(screen.getByRole("button", { name: "Confirm republish on Vinted" }));
  await waitFor(() => expect(open).toHaveBeenCalledWith(URL_, "_blank"));
  expect(await screen.findByText(/blocked the Vinted tab/)).toBeTruthy();
  expect(f).toHaveBeenCalled();
});
