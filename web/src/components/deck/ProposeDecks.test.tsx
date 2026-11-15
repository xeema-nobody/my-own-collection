import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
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

  it("explains each candidate and offers the one-card-away hints on the wishlist", async () => {
    const withWhy = { ...cand(1), archetype: "evolution", why: ["Evolution engine", "Main line Horsea → Seadra (4-3): Bubble 90 damage for 1 energy", "26 Trainers: 9 draw / search"] };
    const hints = [{ name: "Masquerain", needs: "Surskit", copies: 2, type: "Water", card_id: "pokemon:sv1-9" }];
    const fn = mockApi({ "POST /api/decks/proposals": { candidates: [withWhy], clashes: [], notes: [], hints }, "POST /api/wishlist": { id: "w1" }, "/api/decks": [] });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByText(/Main line Horsea → Seadra \(4-3\)/)).toBeInTheDocument();
    expect(screen.getByText("Evolution engine")).toBeInTheDocument();
    expect(screen.getByText(/Masquerain \(2\) needs/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add Surskit to wishlist" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "On wishlist" })).toBeDisabled());
    const call = fn.mock.calls.find(([u, i]) => String(u).endsWith("/api/wishlist") && (i as RequestInit)?.method === "POST")!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toMatchObject({ card_id: "pokemon:sv1-9" });
  });

  it("offers a missing staple Trainer on the wishlist", async () => {
    const hints = [{ kind: "trainer", name: "Boss's Orders", needs: "Boss's Orders", role: "gust", copies: 0, type: null, card_id: "pokemon:sv1-172" }];
    const fn = mockApi({ "POST /api/decks/proposals": { candidates: [cand(1)], clashes: [], notes: [], hints }, "POST /api/wishlist": { id: "w2" }, "/api/decks": [] });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByText(/in your pool \(gust slot empty\)/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add Boss's Orders to wishlist" }));
    const call = fn.mock.calls.find(([u, i]) => String(u).endsWith("/api/wishlist") && (i as RequestInit)?.method === "POST")!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toMatchObject({ card_id: "pokemon:sv1-172" });
  });

  it("lists the Trainers left out with the reason", async () => {
    const withLeft = { ...cand(1), left_out: [{ name: "Rusted Shield", reason: "needs Zamazenta V" }, { name: "Gravity Mountain", reason: "hurts your Stage 2 lines (-30 HP)" }] };
    mockApi({ "POST /api/decks/proposals": { candidates: [withLeft, cand(2)], clashes: [], notes: [] }, "/api/decks": [] });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    const panel = await screen.findByLabelText("Not used and why 1");
    expect(within(panel).getByText("Not used and why (2)")).toBeInTheDocument();
    expect(within(panel).getByText("Rusted Shield")).toBeInTheDocument();
    expect(within(panel).getByText("needs Zamazenta V")).toBeInTheDocument();
    expect(screen.queryByLabelText("Not used and why 2")).toBeNull();
  });

  it("shows an empty state", async () => {
    mockApi({ "POST /api/decks/proposals": { candidates: [], clashes: [], notes: ["No playable line"] } });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByText("No candidates.")).toBeInTheDocument();
  });
});

describe("ProposeDecks polish", () => {
  const stats = { n: 5000, seed: 1, p_basic_opening: 0.9, mean_mulligans: 0.12, p_energy_turn2: 0.8, p_basic_and_energy_opening: 0.7 };
  it("shows energy to add, the accept note, compares odds and tries a candidate", async () => {
    const fn = mockApi({ "POST /api/decks/proposals/playtest/stats": stats, "POST /api/decks/proposals/playtest/start": { state: { seed: 1, turn: 1, mulligans: 0, log: [], zones: { hand: [0], deck: [], discard: [], prizes: [] } }, cards: [{ slot: 0, name: "Charmander", kind: "basic", image: null }] },
      "POST /api/decks/proposals": out, "/api/decks": [] });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    expect(await screen.findByLabelText("Basic energy to add 1")).toHaveTextContent("Basic energy to add: 12");
    expect(screen.getAllByText(/stays? in Deck cards|keeps the cards in Deck cards, reserved/)).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: /Compare opening odds/ }));
    const table = await screen.findByRole("table", { name: "Odds comparison" });
    expect(table).toHaveTextContent("90%");
    await userEvent.click(screen.getAllByRole("button", { name: "Try this deck" })[0]);
    await userEvent.click(await screen.findByRole("button", { name: "Start" }));
    expect(await screen.findByText("Turn 1")).toBeInTheDocument();
    const call = fn.mock.calls.find(([u]) => String(u).includes("/playtest/start"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string).candidate).toMatchObject({ name: "Fire · Charmander 1" });
    expect(fn.mock.calls.some(([u]) => /\/api\/decks\/proposals\/accept/.test(String(u)))).toBe(false);
  });

  it("shows all cards of a candidate sorted Pokémon, Trainer, Energy with xN and the energy image, and Regenerate sends a new seed", async () => {
    const c = { ...cand(1), cards: [
      { stack_id: "t", card_id: "ct", name: "Ultra Ball", supertype: "Trainer", quantity: 3, value: 1, image: "http://img/ub", set: "S", number: "9" },
      { stack_id: "s1", card_id: "c1", name: "Charmander", supertype: "Pokémon", quantity: 2, value: 1, image: "http://img/ch", set: "S", number: "4" }] };
    const fn = mockApi({ "POST /api/decks/proposals": { candidates: [c], clashes: [], notes: [], energy_images: { Fire: "http://img/fire" } }, "/api/decks": [] });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    await userEvent.click(await screen.findByRole("button", { name: "See all cards" }));
    const view = await screen.findByLabelText("All cards 1");
    const heads = Array.from(view.querySelectorAll("h4")).map((h) => h.textContent);
    expect(heads).toEqual(["Pokémon (2)", "Trainer (3)", "Energy (12)"]);
    expect(within(view).getByText("×12")).toBeInTheDocument();
    // count badge must stay readable over any card art: solid dark square, light text
    const badge = within(view).getByText("×12");
    expect(badge.className).toContain("bg-black");
    expect(badge.className).toContain("text-white");
    expect(badge.className).not.toContain("text-accent");
    expect(within(view).getByAltText("Fire Energy")).toHaveAttribute("src", "http://img/fire");
    expect(within(view).getByAltText("Charmander")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Regenerate" }));
    await waitFor(() => expect(fn.mock.calls.filter(([u]) => String(u).endsWith("/api/decks/proposals")).length).toBe(2));
    const bodies = fn.mock.calls.filter(([u]) => String(u).endsWith("/api/decks/proposals")).map(([, i]) => JSON.parse((i as RequestInit).body as string));
    expect(bodies[0].seed ?? 0).toBe(0);
    expect(bodies[1].seed).toBeGreaterThan(0);
  });

  it("sends the Special Energy switch (default on) with the request", async () => {
    const fn = mockApi({ "POST /api/decks/proposals": { candidates: [cand(1)], clashes: [], notes: [] }, "/api/decks": [] });
    renderPage(<ProposeDecks onAccepted={() => {}} />);
    const box = screen.getByLabelText("Use Special Energy");
    expect(box).toBeChecked();
    await userEvent.click(box);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    await screen.findByLabelText("Candidate 1");
    const call = fn.mock.calls.find(([u, i]) => String(u).endsWith("/api/decks/proposals") && (i as RequestInit)?.method === "POST")!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toMatchObject({ special_energy: false });
  });
});
