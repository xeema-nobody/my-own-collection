import { afterEach, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import { mockApi, renderPage } from "../../test/utils";
import CardDetail from "./CardDetail";

afterEach(() => vi.restoreAllMocks());

const CARD = { id: "pokemon:me2pt5-56", name: "Raichu", number: "56", rarity: "Uncommon", types: [], set: { name: "Ascended Heroes" }, images: {}, variants: ["normal", "pokeBall", "energy"], owned: [], sales: [], sales_stats: [] };
const routes = () => ({
  "/api/cards/pokemon%3Ame2pt5-56/price-matrix": { grades: ["raw"], graders: [], sources: [], cells: { raw: {} }, base_currency: "EUR" },
  "/api/cards/pokemon%3Ame2pt5-56/compare": { sources: [], headline: null },
  "/api/cards/pokemon%3Ame2pt5-56/match": {},
  "/api/cards/pokemon%3Ame2pt5-56/fetch-status": {},
  "/api/cards/pokemon%3Ame2pt5-56/prices": [],
  "/api/cards/pokemon%3Ame2pt5-56": CARD,
  "/api/collection": { items: [] }, "/api/admin/price-sources": [], "/api/wishlist": [],
});
const urls = (f: ReturnType<typeof mockApi>, part: string) => f.mock.calls.map(([u]) => String(u)).filter((u) => u.includes(part));

it("Version selector sits above the price lines and every block follows the selected version", async () => {
  const f = mockApi(routes());
  renderPage(<Routes><Route path="/cards/:id" element={<CardDetail />} /></Routes>, "/cards/pokemon%3Ame2pt5-56");
  const heading = await screen.findByRole("heading", { name: "Version" });
  const fetchBtn = await screen.findByRole("button", { name: "Fetch prices" });
  expect(heading.compareDocumentPosition(fetchBtn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();   // Version first, then the fetch line
  expect(screen.queryByText("Compare sources")).toBeNull();
  await waitFor(() => expect(urls(f, "price-matrix").some((u) => u.includes("variant=normal"))).toBe(true));
  await userEvent.click(screen.getByRole("radio", { name: "Energy" }));
  await screen.findByRole("button", { name: "Fetch prices · Energy" });
  await waitFor(() => expect(urls(f, "price-matrix").some((u) => u.includes("variant=energy"))).toBe(true));
  expect(urls(f, "/api/cards/pokemon%3Ame2pt5-56?").some((u) => u.includes("variant=energy"))).toBe(true);   // sold list
  expect(await screen.findByText("Sources · Energy")).toBeInTheDocument();
  expect(screen.getByText("Price history · Energy")).toBeInTheDocument();
});
