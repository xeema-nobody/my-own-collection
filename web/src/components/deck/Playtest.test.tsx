import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Playtest from "./Playtest";

const cards = Array.from({ length: 60 }, (_, i) => ({ slot: i, name: `Card ${i}`, kind: i < 8 ? "basic" : "trainer", image: null }));
const zones = (hand: number[]) => ({ hand, prizes: [20, 21, 22, 23, 24, 25], deck: Array.from({ length: 47 }, (_, i) => 30 + (i % 30)), discard: [] });
const s1 = { seed: 5, turn: 1, mulligans: 2, log: ["Opening hand drawn (2 mulligans), 6 prizes set."], zones: zones([0, 1, 2, 3, 4, 5, 6]) };
const s2 = { ...s1, turn: 2, zones: zones([0, 1, 2, 3, 4, 5, 6, 30]) };

describe("Playtest", () => {
  it("starts, draws on next turn, discards a hand card, restarts, shows odds", async () => {
    const fn = mockApi({
      "POST /api/decks/d1/playtest/start": { state: s1, cards },
      "POST /api/decks/d1/playtest/act": (init: RequestInit) => ({ state: JSON.parse(init.body as string).action === "discard" ? { ...s2, zones: { ...s2.zones, hand: [1, 2, 3, 4, 5, 6, 30], discard: [0] } } : s2 }),
      "/api/decks/d1/playtest/stats": { n: 5000, seed: 1, p_basic_opening: 0.912, mean_mulligans: 0.1, p_energy_turn2: 0.83, p_basic_and_energy_opening: 0.7 },
    });
    const user = userEvent.setup();
    renderPage(<Playtest deckId="d1" />);
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findByText("2 mulligans")).toBeInTheDocument();
    expect(screen.getByText("Hand (7) · click a card to discard it")).toBeInTheDocument();
    expect(screen.getByLabelText("Prizes").children).toHaveLength(6);
    await user.click(screen.getByRole("button", { name: "Next turn" }));
    expect(await screen.findByText("Hand (8) · click a card to discard it")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Discard Card 0" }));
    expect(await screen.findByText("Discard (1)")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Restart" }));
    await waitFor(() => expect(fn.mock.calls.filter(([u]) => String(u).endsWith("/playtest/start"))).toHaveLength(2));
    await user.click(screen.getByRole("button", { name: "Run 5000 simulations" }));
    expect(await screen.findByText(/Basic in opening hand 91\.2%/)).toBeInTheDocument();
  });

  it("shows the server error", async () => {
    mockApi({ "POST /api/decks/d1/playtest/start": { status: 409, body: { detail: "playtest needs a ready deck" } } });
    const user = userEvent.setup();
    renderPage(<Playtest deckId="d1" />);
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("playtest needs a ready deck");
  });
});
