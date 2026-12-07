import { beforeEach, describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import { loadOwnership, saveOwnership, useOwnership } from "../lib/ownership";
import { OwnershipPick } from "./OwnershipControl";
import { OwnershipSwitch } from "./OwnershipControl";
import { BulkMoveOwnership, MoveOwnership } from "./MoveOwnership";

beforeEach(() => localStorage.clear());

function Pick() {
  const [o, set] = useOwnership();
  return <OwnershipPick value={o} onChange={set} />;
}

describe("ownership choice", () => {
  it("defaults to Selling and remembers the last pick per device", async () => {
    expect(loadOwnership()).toBe("selling");
    const user = userEvent.setup();
    renderPage(<Pick />);
    expect(screen.getByRole("radio", { name: "Selling" })).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getByRole("radio", { name: "Own" }));
    expect(localStorage.getItem("moc.ownership")).toBe("own");
    expect(loadOwnership()).toBe("own");
    saveOwnership("selling");
    expect(loadOwnership()).toBe("selling");
  });

  it("the list switch offers All, Own and Selling", async () => {
    let got = "";
    const user = userEvent.setup();
    renderPage(<OwnershipSwitch value="selling" onChange={(v) => { got = v; }} />);
    expect(screen.getAllByRole("radio").map((r) => r.textContent)).toEqual(["All", "Own", "Selling"]);
    await user.click(screen.getByRole("radio", { name: "Own" }));
    expect(got).toBe("own");
  });
});

describe("MoveOwnership", () => {
  it("moves the chosen copies to the other side", async () => {
    let done = false;
    const fn = mockApi({ "POST /api/collection/move-ownership": { to: "own", moved: 1, failed: 0, copies: 2, results: [{ id: "s1", ok: true, moved: 2 }] } });
    const user = userEvent.setup();
    renderPage(<MoveOwnership kind="collection" id="s1" quantity={3} ownership="selling" name="Pidgey" onDone={() => { done = true; }} />);
    await user.click(screen.getByRole("button", { name: "Decrease copies to move" }));
    await user.click(screen.getByRole("button", { name: "Move 2 to Own" }));
    await waitFor(() => expect(done).toBe(true));
    const call = fn.mock.calls.find(([u]) => String(u).includes("move-ownership"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ moves: [{ id: "s1", quantity: 2 }], to: "own" });
  });

  it("an own row offers Move to Selling and uses the deck endpoint for deck cards", async () => {
    const fn = mockApi({ "POST /api/deck-cards/move-ownership": { to: "selling", moved: 1, failed: 0, copies: 1, results: [{ id: "d1", ok: true, moved: 1 }] } });
    const user = userEvent.setup();
    renderPage(<MoveOwnership kind="deck" id="d1" quantity={1} ownership="own" name="Pidgey" />);
    await user.click(screen.getByRole("button", { name: "Move to Selling" }));
    await waitFor(() => expect(fn).toHaveBeenCalled());
    expect(String(fn.mock.calls[0][0])).toContain("/api/deck-cards/move-ownership");
  });

  it("shows the server's refusal", async () => {
    mockApi({ "POST /api/collection/move-ownership": { to: "own", moved: 0, failed: 1, copies: 0, results: [{ id: "s1", ok: false, error: "this stack is on a sale list: clear it first" }] } });
    const user = userEvent.setup();
    renderPage(<MoveOwnership kind="collection" id="s1" quantity={1} ownership="selling" name="Pidgey" />);
    await user.click(screen.getByRole("button", { name: "Move to Own" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/sale list/);
  });

  it("bulk buttons send whole stacks", async () => {
    const fn = mockApi({ "POST /api/collection/move-ownership": { to: "own", moved: 2, failed: 0, copies: 5, results: [] } });
    const user = userEvent.setup();
    renderPage(<BulkMoveOwnership kind="collection" ids={["a", "b"]} />);
    await user.click(screen.getByRole("button", { name: "Move to Own" }));
    await waitFor(() => expect(fn).toHaveBeenCalled());
    expect(JSON.parse((fn.mock.calls[0][1] as RequestInit).body as string)).toEqual({ moves: [{ id: "a" }, { id: "b" }], to: "own" });
  });
});
