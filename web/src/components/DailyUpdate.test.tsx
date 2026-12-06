import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import DailyUpdate from "./DailyUpdate";

const state = (o: object = {}) => ({ last_success: null, age_h: null, due: true, ...o });
afterEach(() => vi.restoreAllMocks());

describe("DailyUpdate", () => {
  it("never run: says so, shows the due hint, POSTs without asking", async () => {
    const f = mockApi({ "/api/admin/daily-update/current": state(), "POST /api/admin/daily-update": { started: true } });
    const ask = vi.spyOn(window, "confirm");
    renderPage(<DailyUpdate />);
    expect(await screen.findByText("due")).toBeInTheDocument();
    expect(screen.getByText(/Last run: never/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Run daily update" }));
    await waitFor(() => expect(f.mock.calls.some(([u, i]) => String(u).endsWith("/api/admin/daily-update") && i?.method === "POST")).toBe(true));
    expect(ask).not.toHaveBeenCalled();
  });

  it("ran 3 h ago: no due hint, asks before running again, no request when declined", async () => {
    const f = mockApi({ "/api/admin/daily-update/current": state({ status: "ok", finished_at: "2026-12-06T09:00:00Z", age_h: 3, due: false,
      last_success: "2026-12-06T09:00:00Z", stats: { phase: null, summary: "refresh ok (3 cards)", phases: [] } }) });
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderPage(<DailyUpdate />);
    expect(await screen.findByText("ok")).toBeInTheDocument();
    expect(screen.queryByText("due")).toBeNull();
    expect(screen.getByText("refresh ok (3 cards)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Run daily update" }));
    expect(ask).toHaveBeenCalledWith("Already ran 3 h ago, run again?");
    expect(f.mock.calls.some(([, i]) => i?.method === "POST")).toBe(false);
  });

  it("running: button disabled and shows the phase", async () => {
    mockApi({ "/api/admin/daily-update/current": state({ status: "running", started_at: "2026-12-06T09:00:00Z",
      stats: { phase: "fetch", summary: null, phases: [] } }) });
    renderPage(<DailyUpdate />);
    const b = await screen.findByRole("button", { name: /Updating: fetch/ });
    expect(b).toBeDisabled();
  });
});
