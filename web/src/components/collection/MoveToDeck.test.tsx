import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import MoveToDeck from "./MoveToDeck";

describe("MoveToDeck", () => {
  it("moves the chosen copies and reports done", async () => {
    let done = false;
    const fn = mockApi({ "POST /api/collection/s1/move-to-deck": { moved: 2, collection_left: 1, deck_card: {} } });
    const user = userEvent.setup();
    renderPage(<MoveToDeck id="s1" quantity={3} name="Pidgey" onDone={() => { done = true; }} />);
    await user.click(screen.getByRole("button", { name: "Move to Deck cards" }));
    await user.click(screen.getByRole("button", { name: "Decrease copies to move" }));
    await user.click(screen.getByRole("button", { name: "Move 2" }));
    await waitFor(() => expect(done).toBe(true));
    const call = fn.mock.calls.find(([u]) => String(u).includes("move-to-deck"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ quantity: 2 });
  });

  it("shows the server's refusal", async () => {
    mockApi({ "POST /api/collection/s1/move-to-deck": { status: 409, body: { detail: "this stack is on a sale list: clear it first" } } });
    const user = userEvent.setup();
    renderPage(<MoveToDeck id="s1" quantity={1} name="Pidgey" />);
    await user.click(screen.getByRole("button", { name: "Move to Deck cards" }));
    await user.click(screen.getByRole("button", { name: "Move 1" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/sale list/);
  });
});
