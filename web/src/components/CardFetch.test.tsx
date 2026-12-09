import { afterEach, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import CardFetch from "./CardFetch";

afterEach(() => vi.restoreAllMocks());

it("fetches the selected print and says so on the button", async () => {
  const f = mockApi({ "POST /api/cards/pokemon:a-1/fetch-prices": { started: true, cards: 1 }, "/api/admin/fetcher-status": { up: true } });
  renderPage(<CardFetch cardId="pokemon:a-1" variant="pokeBall" variantLabel="Poké Ball" />);
  await userEvent.click(screen.getByRole("button", { name: "Fetch prices · Poké Ball" }));
  await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("fetch-prices"))).toBe(true));
  const call = f.mock.calls.find(([u]) => String(u).includes("fetch-prices"))!;
  expect(JSON.parse(String(call[1]!.body))).toMatchObject({ variant: "pokeBall", force: false });
});

it("plain button and no variant for the base print", async () => {
  const f = mockApi({ "POST /api/cards/pokemon:a-1/fetch-prices": { started: true, cards: 1 }, "/api/admin/fetcher-status": { up: true } });
  renderPage(<CardFetch cardId="pokemon:a-1" />);
  await userEvent.click(screen.getByRole("button", { name: "Fetch prices" }));
  await waitFor(() => expect(f.mock.calls.some(([u]) => String(u).includes("fetch-prices"))).toBe(true));
  expect(JSON.parse(String(f.mock.calls.find(([u]) => String(u).includes("fetch-prices"))![1]!.body))).not.toHaveProperty("variant");
});
