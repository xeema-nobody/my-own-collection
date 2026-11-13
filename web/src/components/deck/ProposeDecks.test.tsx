import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import ProposeDecks from "./ProposeDecks";

const cand = (n: number) => ({ name: `Fire · Charmander ${n}`, level: "beginner", power: "casual", theme: "Fire", energy: { Fire: 12 }, total: 60, ready: true,
  verdict: "Playable, beginner-friendly (Basic in opening hand 88%, energy by turn 2 90%)", errors: [], warnings: [], weak: [],
  playtest: { n: 500, seed: 1, p_basic_opening: 0.88, mean_mulligans: 0.1, p_energy_turn2: 0.9, p_basic_and_energy_opening: 0.7 },
  suggested_level: "beginner", suggested_power: "casual", estimate: { value: 250, unpriced: 0 },
  cards: [{ stack_id: "s1", card_id: "c1", name: "Charmander", supertype: "Pokémon", quantity: 4, value: 100, image: null, set: "Base", number: "4" }] });
const out = { candidates: [cand(1), cand(2)], clashes: [{ stack_id: "s1", name: "Charmander", free: 4, wanted: { "0": 4, "1": 4 } }], notes: ["No theme given: Fire is the best supplied type"] };

describe("ProposeDecks", () => {
  it("proposes, shows odds, energy and clashes, and accepts only on click", async () => {
    const accepted: string[] = [];
    const fn = mockApi({ "POST /api/decks/proposals/accept": { id: "new1" }, "POST /api/decks/proposals": out, "/api/decks": [] });
    renderPage(<ProposeDecks onAccepted={(id) => accepted.push(id)} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByLabelText("Candidate 2")).toBeInTheDocument();
    expect(screen.getAllByText("12 Fire")).toHaveLength(2);
    expect(screen.getAllByText("Basic opening 88%")).toHaveLength(2);
    expect(screen.getByText(/Shared copies/)).toBeInTheDocument();
    expect(screen.getByText(/Charmander: 4 free, wanted by #1 \(4\), #2 \(4\)/)).toBeInTheDocument();
    expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "POST" && String(fn.mock.calls[0][0]).includes("/accept"))).toBe(false);
    await userEvent.click(screen.getAllByRole("button", { name: "Accept this deck" })[0]);
    await waitFor(() => expect(accepted).toEqual(["new1"]));
    const call = fn.mock.calls.find(([u]) => String(u).includes("/proposals/accept"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toMatchObject({ name: "Fire · Charmander 1", energy: { Fire: 12 }, cards: [{ stack_id: "s1", quantity: 4 }] });
  });

  it("shows an empty state", async () => {
    mockApi({ "POST /api/decks/proposals": { candidates: [], clashes: [], notes: ["No playable line"] } });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByText("No candidates.")).toBeInTheDocument();
  });
});
