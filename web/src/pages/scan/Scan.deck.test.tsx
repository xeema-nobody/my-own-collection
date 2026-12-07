import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Scan from "./Scan";

vi.mock("../../lib/scan", async (orig) => ({ ...(await orig<typeof import("../../lib/scan")>()), resizePhoto: vi.fn(async (b: Blob) => b) }));

const card = { id: "pokemon:base1-4", name: "Charizard", number: "4", printed_total: 102, set: { id: "base1", name: "Base" }, year: 1999,
  rarity: "Rare Holo", image: null, variants: ["holofoil"], price: 41846, language: "en", edition_note: null, owned_qty: 0, owned: [] };
const IDENT = { text: "Charizard", confidence: "high", names: ["charizard"], total: 1, cards: [card] };
const ADDED = { label: "Charizard, Base (deck cards)", stack: { id: "d1", quantity: 3 }, event: { id: "e1" } };

describe("Scan page: Deck cards mode", () => {
  beforeEach(() => { localStorage.clear(); localStorage.setItem("scan.mode", "deck"); });

  it("asks for copies, no condition, adds to the deck inventory only after the tap, and remembers the copies", async () => {
    const api = mockApi({ "POST /api/scan/identify": IDENT, "POST /api/scan/add-deck": ADDED, "POST /api/scan/add": ADDED });
    const user = userEvent.setup();
    renderPage(<Scan />, "/scan");
    await user.upload(screen.getByLabelText("Take a photo of the card"), new File(["x"], "c.jpg", { type: "image/jpeg" }));
    await user.click(await screen.findByRole("button", { name: /Charizard, Base 4/ }));
    expect(screen.queryByRole("radio", { name: "LP" })).not.toBeInTheDocument(); // no condition form
    expect(api.mock.calls.some(([u]) => String(u).includes("/api/scan/add"))).toBe(false);
    await user.click(screen.getByRole("button", { name: "Increase copies" }));
    await user.click(screen.getByRole("button", { name: "Increase copies" }));
    await user.click(screen.getByRole("button", { name: /Add 3 to Deck cards/ }));
    expect(await screen.findByText(/Added: Charizard, Base \(deck cards\)/)).toBeInTheDocument();
    const call = api.mock.calls.find(([u]) => String(u).includes("/api/scan/add-deck"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ card_id: "pokemon:base1-4", variant: "holofoil", language: "en", quantity: 3, ownership: "selling" });
    expect(api.mock.calls.some(([u]) => String(u).endsWith("/api/scan/add"))).toBe(false);
    expect(localStorage.getItem("scan.deckCopies")).toBe("3");
  });
});
