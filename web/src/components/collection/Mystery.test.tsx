import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import MysteryProposer from "./MysteryProposer";
import MysteryProduct from "./MysteryProduct";
import MysteryPanel from "./MysteryPanel";

const proposal = (seed: number, over = {}) => ({ picks: [{ source: "collection", stack_id: "s1", card_id: "c1", name: "Charizard", unit_value: 3000, quantity: 1 },
  { source: "deck", stack_id: "d1", card_id: "c2", name: "Pikachu", unit_value: 500, quantity: 2 }], total: 4000, ratio: 0.8, reached: true, seed, pool: 9, pool_copies: 14, ratio_min: 70, ratio_max: 85, ...over });
const product = (over = {}) => ({ id: "p1", type: "booster", price: 5000, currency: "EUR", state: "active", include_slabs: false, stack_id: "st", card_id: "other:pokemon:m",
  title: "Mystery booster - 3 cards", description: "A surprise", category: "Trading card lots", condition: "Good", parcel: "medium", url: null, copies: 3, contents_value: 4000, unpriced_items: 0, ratio: 0.8, photos: 3,
  items: [{ source: "collection", stack_id: "s1", card_id: "c1", name: "Charizard", kind: "single", quantity: 1, unit_value: 3000 }, { source: "deck", stack_id: "d1", card_id: "c2", name: "Pikachu", kind: "deck", quantity: 2, unit_value: 500 }],
  created_at: "2026-11-24T00:00:00Z", updated_at: "2026-11-24T00:00:00Z", ...over });
const settings = { ratio_min: 70, ratio_max: 85 };
const bodyOf = (fn: ReturnType<typeof mockApi>, path: string) => JSON.parse((fn.mock.calls.find(([u, i]) => String(u).includes(path) && (i as RequestInit | undefined)?.method === "POST")![1] as RequestInit).body as string);

describe("MysteryProposer", () => {
  it("proposes in euros, rerolls with a new seed, and accept sends exactly the shown picks", async () => {
    let n = 0;
    const fn = mockApi({ "POST /api/mystery/propose": () => proposal(++n), "POST /api/mystery": product(), "/api/mystery/settings": settings });
    renderPage(<MysteryProposer open onClose={() => {}} />);
    await waitFor(() => expect(screen.getByLabelText("Ratio from")).toHaveValue("70"));
    expect(screen.getByLabelText("Ratio to")).toHaveValue("85");
    await userEvent.type(screen.getByLabelText("Mystery price"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByText(/2 × Pikachu/)).toBeInTheDocument();
    expect(bodyOf(fn, "/propose")).toMatchObject({ type: "booster", price: 5000, include_slabs: false, ratio_min: 70, ratio_max: 85 });
    expect(bodyOf(fn, "/propose").seed).toBeUndefined();
    await userEvent.click(screen.getByRole("button", { name: /Reroll/ }));
    await waitFor(() => expect(fn.mock.calls.filter(([u]) => String(u).endsWith("/propose")).length).toBe(2));
    const second = JSON.parse((fn.mock.calls.filter(([u]) => String(u).endsWith("/propose"))[1][1] as RequestInit).body as string);
    expect(typeof second.seed).toBe("number");
    await userEvent.click(screen.getByRole("button", { name: /Accept/ }));
    await waitFor(() => expect(fn.mock.calls.some(([u, i]) => String(u).endsWith("/api/mystery") && (i as RequestInit | undefined)?.method === "POST")).toBe(true));
    const call = fn.mock.calls.find(([u, i]) => String(u).endsWith("/api/mystery") && (i as RequestInit | undefined)?.method === "POST")!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ type: "booster", price: 5000, include_slabs: false,
      picks: [{ source: "collection", stack_id: "s1", quantity: 1 }, { source: "deck", stack_id: "d1", quantity: 2 }] });
  });

  it("warns when the pool cannot reach the ratio and blocks accept on an empty proposal", async () => {
    mockApi({ "POST /api/mystery/propose": proposal(1, { picks: [], total: 0, ratio: 0, reached: false }), "/api/mystery/settings": settings });
    renderPage(<MysteryProposer open onClose={() => {}} />);
    await userEvent.type(await screen.findByLabelText("Mystery price"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByText(/Nothing in the pool fits this price/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Accept/ })).toBeDisabled();
  });

  it("refuses a bad price or ratio before calling the API", async () => {
    const fn = mockApi({ "/api/mystery/settings": settings });
    renderPage(<MysteryProposer open onClose={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "Propose" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Price must be/);
    expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "POST")).toBe(false);
  });

  it("saves the ratio as the new default", async () => {
    const fn = mockApi({ "PUT /api/mystery/settings": { ratio_min: 60, ratio_max: 85 }, "/api/mystery/settings": settings });
    renderPage(<MysteryProposer open onClose={() => {}} />);
    await waitFor(() => expect(screen.getByLabelText("Ratio from")).toHaveValue("70"));
    await userEvent.clear(screen.getByLabelText("Ratio from"));
    await userEvent.type(screen.getByLabelText("Ratio from"), "60");
    await userEvent.click(screen.getByRole("button", { name: "Save as default" }));
    await waitFor(() => expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "PUT")).toBe(true));
    expect(JSON.parse((fn.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "PUT")![1] as RequestInit).body as string)).toEqual({ ratio_min: 60, ratio_max: 85 });
  });
});

describe("MysteryProduct", () => {
  const routes = (over = {}) => ({ "/api/mystery/p1/candidates": [], "/api/mystery/p1/photos": [], "/api/mystery/p1": product(over) });

  it("shows contents and needs a confirm before dissolving", async () => {
    const fn = mockApi({ "POST /api/mystery/p1/dissolve": { dissolved: true, copies: 3 }, ...routes() });
    renderPage(<MysteryProduct id="p1" onClose={() => {}} />);
    expect(await screen.findByText(/2 × Pikachu/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Dissolve" }));
    expect(screen.getByText(/moves all 3 items back to their stacks/)).toBeInTheDocument();
    expect(fn.mock.calls.some(([u]) => String(u).endsWith("/dissolve"))).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Confirm dissolve" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).endsWith("/dissolve"))).toBe(true));
  });

  it("price change is saved in cents, queue is blocked without photos", async () => {
    const fn = mockApi({ "PATCH /api/mystery/p1": product({ price: 6000 }), ...routes({ photos: 0 }) });
    renderPage(<MysteryProduct id="p1" onClose={() => {}} />);
    await userEvent.clear(await screen.findByLabelText("Product price"));
    await userEvent.type(screen.getByLabelText("Product price"), "60");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "PATCH")).toBe(true));
    expect(JSON.parse((fn.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "PATCH")![1] as RequestInit).body as string)).toMatchObject({ price: 6000 });
    await waitFor(() => expect(screen.getByRole("button", { name: "Queue for Vinted" })).toBeDisabled());
  });

  it("adds a candidate item and takes one out", async () => {
    const fn = mockApi({ "POST /api/mystery/p1/items/remove": product(), "POST /api/mystery/p1/items": product(),
      ...routes(), "/api/mystery/p1/candidates": [{ source: "collection", stack_id: "s9", card_id: "c9", name: "Penny sleeves", free: 20, unit_value: 5 }] });
    renderPage(<MysteryProduct id="p1" onClose={() => {}} />);
    await userEvent.clear(await screen.findByLabelText("Quantity of Penny sleeves"));
    await userEvent.type(screen.getByLabelText("Quantity of Penny sleeves"), "10");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).endsWith("/p1/items"))).toBe(true));
    expect(bodyOf(fn, "/p1/items")).toEqual({ picks: [{ source: "collection", stack_id: "s9", quantity: 10 }] });
    await userEvent.click(screen.getByRole("button", { name: "Take one Pikachu out" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).endsWith("/items/remove"))).toBe(true));
    expect(bodyOf(fn, "/items/remove")).toEqual({ picks: [{ source: "deck", stack_id: "d1", quantity: 1 }] });
  });

  it("a queued or sold product is read-only", async () => {
    mockApi(routes({ state: "queued" }));
    renderPage(<MysteryProduct id="p1" onClose={() => {}} />);
    expect(await screen.findByLabelText("Product price")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Dissolve" })).toBeNull();
  });
});

describe("MysteryPanel", () => {
  it("lists open products and hides sold ones", async () => {
    mockApi({ "/api/mystery": [product(), product({ id: "p2", title: "Old one", state: "sold" })] });
    renderPage(<MysteryPanel />);
    expect(await screen.findByRole("button", { name: "Mystery booster - 3 cards" })).toBeInTheDocument();
    expect(screen.queryByText("Old one")).toBeNull();
  });
});
