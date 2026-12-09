import { describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Reprice from "./Reprice";

const row = (o: object = {}) => ({
  item_id: "s1", card_id: "pokemon:a-1", name: "Spiritomb", set: "Lost Origin", number: "TG09", grade_key: "raw", quantity: 1,
  platform: "vinted", url: "https://www.vinted.nl/items/1-x", currency: "EUR", asking_price: 400, market: 500, change_pct: 25,
  change_amount: 100, suggested: 550, needs_platform_update: false, warnings: [], last_sold: null, ...o });
const table = (rows: object[]) => ({ markup_pct: 10, threshold_pct: 5, rows });

describe("Reprice page", () => {
  it("shows PriceCharting (≈ when estimated) + sold average, and sorts by a column header", async () => {
    mockApi({ "/api/reprice": table([
      row({ item_id: "a", name: "Alpha", asking_price: 300, pricecharting: { value: 133, estimated: true }, pc_change_pct: -55.7, sold_avg: { avg: 149, n: 10 } }),
      row({ item_id: "b", name: "Beta", asking_price: 900 }), row({ item_id: "c", name: "Gamma", asking_price: 100 })]) });
    renderPage(<Reprice />);
    expect(await screen.findByText(/≈\s*€?1[.,]33/)).toBeInTheDocument();
    expect(screen.getByText("(10)")).toBeInTheDocument();
    expect(screen.getByText("-55.7%")).toBeInTheDocument();
    const names = () => screen.getAllByRole("link", { name: /Alpha|Beta|Gamma/ }).map((a) => a.textContent);
    await userEvent.click(screen.getByRole("button", { name: "Asking" }));
    expect(names()).toEqual(["Beta", "Alpha", "Gamma"]);
    await userEvent.click(screen.getByRole("button", { name: "Asking" }));
    expect(names()).toEqual(["Gamma", "Alpha", "Beta"]);
    await userEvent.click(screen.getByRole("button", { name: "Market" }));
    expect(names()[2]).toBe("Alpha");   // reference = PriceCharting 1.33 for Alpha, market 5.00 for the others: highest first
  });

  it("Fetched column shows the fetch day and sorts, rows without it last", async () => {
    mockApi({ "/api/reprice": table([row({ item_id: "a", name: "Alpha", fetched: "2026-12-01" }), row({ item_id: "b", name: "Beta", fetched: "2026-12-05" }),
      row({ item_id: "c", name: "Gamma", fetched: null })]) });
    renderPage(<Reprice />);
    expect(await screen.findByText("2026-12-05")).toBeInTheDocument();
    const names = () => screen.getAllByRole("link", { name: /Alpha|Beta|Gamma/ }).map((a) => a.textContent);
    await userEvent.click(screen.getByRole("button", { name: "Fetched" }));
    expect(names()).toEqual(["Beta", "Alpha", "Gamma"]);
  });

  it("Update all on Vinted: only confirmed rows with a link, after a second click, then opens one Vinted tab", async () => {
    const open = vi.spyOn(window, "open").mockReturnValue({} as Window);
    const f = mockApi({
      "/api/reprice": table([row({ item_id: "a", name: "Alpha", needs_platform_update: true }), row({ item_id: "b", name: "Beta" }),
        row({ item_id: "c", name: "Gamma", needs_platform_update: true, url: null })]),
      "POST /api/collection/listing-pack": { platform: "vinted", strategy: "market", pct: 0, missing: [], items: [
        { item_id: "a", title: "T", description: "D", price: 175, currency: "EUR", vinted_condition: "good", vinted_parcel: "small" }] },
      "POST /api/publish/confirm": { queued: 1, failed: 0, results: [{ item_id: "a", ok: true, id: "q1" }] },
      "/api/publish/queue": [] });
    renderPage(<Reprice />);
    const btn = await screen.findByRole("button", { name: /Update all on Vinted \(1\)/ });
    await userEvent.click(btn);
    expect(f.mock.calls.some(([u]) => String(u).includes("listing-pack"))).toBe(false);   // nothing sent before the confirm click
    await userEvent.click(screen.getByRole("button", { name: "Yes, update" }));
    await waitFor(() => expect(open).toHaveBeenCalledTimes(1));
    const pack = f.mock.calls.find(([u]) => String(u).includes("listing-pack"))!;
    expect(JSON.parse(String(pack[1]!.body)).ids).toEqual(["a"]);
    expect(await screen.findByText(/1 queued for Vinted/)).toBeInTheDocument();
    open.mockRestore();
  });

  it("empty state", async () => {
    mockApi({ "/api/reprice": table([]) });
    renderPage(<Reprice />);
    expect(await screen.findByText("Nothing listed")).toBeInTheDocument();
  });

  it("suggested price prefilled, edit + Confirm sends cents for that platform", async () => {
    const f = mockApi({ "/api/reprice": table([row()]), "POST /api/reprice/confirm": { id: "s1" } });
    renderPage(<Reprice />);
    const input = await screen.findByLabelText("Suggested Spiritomb vinted") as HTMLInputElement;
    expect(input.value).toBe("5.50");
    await userEvent.clear(input);
    await userEvent.type(input, "4,75");
    await userEvent.click(screen.getByRole("button", { name: /Confirm/ }));
    await waitFor(() => expect(f.mock.calls.some(([, i]) => i?.method === "POST")).toBe(true));
    const call = f.mock.calls.find(([u]) => String(u).includes("/api/reprice/confirm"))!;
    expect(JSON.parse(String(call[1]!.body))).toEqual({ item_id: "s1", platform: "vinted", asking_price: 475 });
  });

  it("one row per copy; Confirm prices that copy only", async () => {
    const f = mockApi({ "/api/reprice": table([row({ quantity: 2, copy: 1 }), row({ quantity: 2, copy: 2, asking_price: 300, suggested: 350 })]),
      "POST /api/reprice/confirm": { id: "s1" } });
    renderPage(<Reprice />);
    const two = await screen.findByLabelText("Suggested Spiritomb vinted copy 2") as HTMLInputElement;
    expect(two.value).toBe("3.50");
    expect(screen.getByText(/copy 1 of 2/)).toBeInTheDocument();
    await userEvent.clear(two);
    await userEvent.type(two, "3,25");
    await userEvent.click(screen.getAllByRole("button", { name: /Confirm/ })[1]);
    await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("/api/reprice/confirm"))).toBe(true));
    const call = f.mock.calls.find(([u]) => String(u).includes("/api/reprice/confirm"))!;
    expect(JSON.parse(String(call[1]!.body))).toEqual({ item_id: "s1", copy: 2, platform: "vinted", asking_price: 325 });
  });

  it("no market price: empty suggestion, Confirm disabled; flagged Vinted row offers Update on Vinted", async () => {
    mockApi({ "/api/reprice": table([row({ market: null, suggested: null, change_pct: null, change_amount: null, warnings: ["no market price"] }),
      row({ item_id: "s2", name: "Kleavor V", needs_platform_update: true, last_sold: { price: 300, currency: "EUR", price_base: 300, source: "altxyz", sold_at: "2026-11-10", condition_unknown: true } })]) });
    renderPage(<Reprice />);
    expect(await screen.findByText("no price")).toBeInTheDocument();
    expect((screen.getByLabelText("Suggested Spiritomb vinted") as HTMLInputElement).value).toBe("");
    expect((screen.getAllByRole("button", { name: /Confirm/ })[0] as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("condition unknown")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Update on Vinted" })).toBeInTheDocument();
  });

  it("paginates and filters client-side", async () => {
    const rows = Array.from({ length: 60 }, (_, n) => row({ item_id: `s${n}`, name: `Card${n}`, set: n < 5 ? "Lost Origin" : "Other", asking_price: 100 + n * 100 }));
    mockApi({ "/api/reprice": table(rows) });
    renderPage(<Reprice />);
    expect(await screen.findByText("1-50 of 60")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("51-60 of 60")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Search"), "Card7");
    expect(await screen.findByText("1-1 of 1")).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Search"));
    await userEvent.type(screen.getByLabelText("Asking min"), "55");
    expect(await screen.findByText("1-6 of 6")).toBeInTheDocument();
  });
});
