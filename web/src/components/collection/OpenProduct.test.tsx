import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import OpenProduct from "./OpenProduct";
import { exitLabel } from "./RemoveStack";

afterEach(() => vi.restoreAllMocks());

const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
const reply = (body: unknown) => vi.fn().mockResolvedValue({ ok: true, status: 201, json: async () => body, text: async () => "{}" });

it("opens units with date, extras and note, then shows the result", async () => {
  const f = reply({ opening_id: "o1", opened: 2, left: 1, stack_deleted: false, pulled: [] });
  vi.stubGlobal("fetch", f);
  wrap(<OpenProduct id="s1" quantity={3} name="Booster Box" />);
  await userEvent.click(screen.getByRole("button", { name: "Open product" }));
  await userEvent.clear(screen.getByLabelText("Units opened"));
  await userEvent.type(screen.getByLabelText("Units opened"), "2");
  await userEvent.type(screen.getByLabelText("Extras"), "code card, coin");
  await userEvent.click(screen.getByRole("button", { name: "Mark opened (2)" }));
  await screen.findByText(/Opened 2 × Booster Box, 1 left/);
  const [url, init] = f.mock.calls[0];
  expect(url).toContain("/api/collection/s1/open");
  expect(JSON.parse(init.body)).toMatchObject({ quantity: 2, extras: "code card, coin", pulled: [] });
});

it("caps units at the stack and warns when it opens the whole stack", async () => {
  wrap(<OpenProduct id="s1" quantity={2} name="ETB" />);
  await userEvent.click(screen.getByRole("button", { name: "Open product" }));
  await userEvent.clear(screen.getByLabelText("Units opened"));
  await userEvent.type(screen.getByLabelText("Units opened"), "9");
  expect(screen.getByRole("button", { name: "Mark opened (2)" })).toBeTruthy();
  expect(screen.getByText(/opens the whole stack/)).toBeTruthy();
});

it("history label for the opened reason", () => {
  expect(exitLabel("opened")).toBe("Opened");
});

it("limits the pull search to the product's set; sets can be removed or all sets searched", async () => {
  wrap(<OpenProduct id="s1" quantity={1} name="Box" setId="sv3" setName="Obsidian Flames" />);
  await userEvent.click(screen.getByRole("button", { name: "Open product" }));
  expect(screen.getByText("Obsidian Flames")).toBeTruthy();
  expect(screen.getByLabelText("Add set")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Search all sets" }));
  expect(screen.getByText("all sets")).toBeTruthy();
  expect(screen.queryByLabelText("Add set")).toBeNull();
});

it("a collection box starts with every set released the same day (30th Celebration = me55 + me55c + 30th-c)", async () => {
  const sets = [{ external_id: "30th-c", name: "30th Classic Collection", release_date: "2026-09-16T00:00:00+00:00" },
    { external_id: "me55", name: "30th Celebration", release_date: "2026-09-16T00:00:00+00:00" },
    { external_id: "me55c", name: "30th Celebration: Classic Collection", release_date: "2026-09-16T00:00:00+00:00" },
    { external_id: "sv3", name: "Obsidian Flames", release_date: "2023-08-11T00:00:00+00:00" }];
  vi.stubGlobal("fetch", reply(sets));
  wrap(<OpenProduct id="s1" quantity={1} name="Box" setId="30th-c" setName="30th Classic Collection" />);
  await userEvent.click(screen.getByRole("button", { name: "Open product" }));
  expect(await screen.findByText(/30th Celebration \(me55\)/)).toBeTruthy();
  expect(screen.getByText(/30th Celebration: Classic Collection \(me55c\)/)).toBeTruthy();
  expect(screen.queryByText(/Obsidian Flames/)).toBeNull();
});
