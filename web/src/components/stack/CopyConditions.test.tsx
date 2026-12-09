import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import CopyConditions from "./CopyConditions";

afterEach(() => vi.restoreAllMocks());
const wrap = (ui: React.ReactElement) => render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
const ok = (body: unknown) => vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => body, text: async () => "{}" });

it("shows one condition select per copy with the override", async () => {
  vi.stubGlobal("fetch", ok([]));
  wrap(<CopyConditions id="s1" quantity={3} condition="NM" copy_conditions={{ "2": "EX" }} />);
  expect(screen.getByLabelText("Condition copy 1").textContent).toContain("NM");
  expect(screen.getByLabelText("Condition copy 2").textContent).toContain("EX");
  expect(screen.getByLabelText("Condition copy 3").textContent).toContain("NM");
});

it("a stack of one copy has one select; changing it calls PUT .../copies/1/condition", async () => {
  const f = ok({ id: "s1" });
  vi.stubGlobal("fetch", f);
  wrap(<CopyConditions id="s1" quantity={1} condition="NM" />);
  expect(screen.getAllByRole("combobox").length).toBe(1);
  await userEvent.click(screen.getByLabelText("Condition"));
  await userEvent.click(await screen.findByRole("option", { name: "LP" }));
  await waitFor(() => expect(f).toHaveBeenCalled());
  const call = f.mock.calls.find(([u]) => String(u).includes("/copies/1/condition"))!;
  expect(call[1].method).toBe("PUT");
  expect(JSON.parse(call[1].body)).toMatchObject({ condition: "LP" });
});
