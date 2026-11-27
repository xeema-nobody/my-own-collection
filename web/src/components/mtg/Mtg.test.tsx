import { describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import MtgPropose from "./MtgPropose";
import MtgDeckEditor from "./MtgDeckEditor";
import MtgReport from "./MtgReport";

const pick = (over = {}) => ({ stack_id: "c1", card_id: "mtg:a-1", name: "Edgar Markov", image: null, identity: ["R", "W", "B"], free: 1, set: "Test", number: "1",
  unit: 500, cmc: 6, role: null, kind: "creature", type: "Legendary Creature — Vampire Knight", ...over });
const counts = { total: 100, commanders: 1, lands: 37, basic: 30, nonbasic_lands: 7, utility_lands: 1, virtual: 30 };
const targets = [{ role: "ramp", have: 7, target: 10 }, { role: "draw", have: 10, target: 10 }, { role: "tutor", have: 1, target: 2, min: 1 }];
const msg = (code: string, text: string) => ({ code, text });
const cand = (n: number) => ({ name: `Edgar Markov ${n}`, power: "mid", theme: "tribal", tribes: ["Vampire"], commanders: ["c1"], basic_fill: { Plains: 10, Swamp: 20 },
  cards: [{ stack_id: "c1", card_id: "mtg:a-1", name: "Edgar Markov", quantity: 1, commander: true, image: null, set: "T", number: "1", unit: 500, value: 500, cmc: 6, mana_cost: null,
    color_identity: ["R", "W", "B"], role: null, kind: "creature", land: 0, type: "Legendary Creature" },
  { stack_id: "s2", card_id: "mtg:a-2", name: "Vampire Nighthawk", quantity: 1, commander: false, image: null, set: "T", number: "2", unit: 100, value: 100, cmc: 3, mana_cost: "{1}{B}{B}",
    color_identity: ["B"], role: null, kind: "creature", land: 0, type: "Creature — Vampire Shade" },
  { stack_id: null, card_id: null, name: "Plains", quantity: 10, commander: false, image: null, set: null, number: null, unit: null, value: null, cmc: 0, mana_cost: null,
    color_identity: ["W"], role: null, kind: "land", land: 1, type: "Basic Land — Plains", virtual: true }],
  total: 100, ready: true, verdict: "Ready, 100 cards", errors: [], warnings: [], info: [], counts, roles: { ramp: 7 }, targets, curve: [0, 1, 2, 3, 0, 0, 0, 0], pips: { B: 4 },
  identity: ["R", "W", "B"], estimate: { value: 600, unpriced: 0 }, why: ["Theme: tribal (Vampire), 12 on-theme cards", "ramp 7 / 10: not enough owned ramp"],
  left_out: [{ name: "Sol Ring", why: "casual deck: no tutors or fast mana" }], shortfalls: [{ role: "ramp", have: 7, target: 10, reason: "not enough owned ramp" }], missing: 3,
  hints: [{ card_id: "mtg:h-1", name: "Cultivate", image: null, variant: "normal", role: "ramp", why: "fills ramp (7 / 10), on theme" }] });

describe("MtgPropose", () => {
  it("Singles toggle: asks the picker and the proposal for Singles and marks them", async () => {
    const fn = mockApi({ "POST /api/mtg-decks/proposals": { candidates: [{ ...cand(1), cards: [...cand(1).cards, { ...cand(1).cards[1], stack_id: "s7", name: "Brainstorm", source: "collection" }] }] },
      "/api/mtg-decks/commanders": [pick({ source: "collection" })] });
    renderPage(<MtgPropose onAccepted={() => {}} />);
    await userEvent.click(await screen.findByLabelText(/Include Singles from my collection/));
    await userEvent.click(await screen.findByRole("button", { name: "Pick Edgar Markov" }));
    expect(screen.getByText("Single")).toBeInTheDocument();
    expect(fn.mock.calls.some(([u]) => String(u).includes("/commanders") && String(u).includes("singles=true"))).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    const c1 = await screen.findByLabelText("Candidate 1");
    const body = JSON.parse((fn.mock.calls.find(([u]) => String(u).endsWith("/proposals"))![1] as RequestInit).body as string);
    expect(body).toMatchObject({ singles: true });
    await userEvent.click(within(c1).getByRole("button", { name: /Show cards/ }));
    expect(within(c1).getByText(/Brainstorm/).parentElement).toHaveTextContent("(Single)");
  });

  it("picks a commander, proposes, shows why / hints, wishes a hint and accepts only on click", async () => {
    const accepted: string[] = [];
    const fn = mockApi({ "POST /api/wishlist": { id: "w1" }, "POST /api/mtg-decks/proposals/accept": { id: "deck1" }, "POST /api/mtg-decks/proposals": { candidates: [cand(1), cand(2)] },
      "/api/mtg-decks/commanders": [pick()] });
    renderPage(<MtgPropose onAccepted={(id) => accepted.push(id)} />);
    await userEvent.click(await screen.findByRole("button", { name: "Pick Edgar Markov" }));
    await userEvent.click(screen.getByRole("button", { name: "Propose" }));
    const c1 = await screen.findByLabelText("Candidate 1");
    expect(within(c1).getByText(/ramp 7 \/ 10: not enough owned ramp/)).toBeInTheDocument();
    expect(within(c1).getByText("3 slots missing")).toBeInTheDocument();
    expect(fn.mock.calls.some(([u]) => String(u).includes("/accept"))).toBe(false);
    const body = JSON.parse((fn.mock.calls.find(([u]) => String(u).endsWith("/proposals"))![1] as RequestInit).body as string);
    expect(body).toMatchObject({ commanders: ["c1"], power: "mid", count: 3 });
    await userEvent.click(within(c1).getByRole("button", { name: "Add to wishlist" }));
    await waitFor(() => expect(within(c1).getByRole("button", { name: "On wishlist" })).toBeDisabled());
    expect(JSON.parse((fn.mock.calls.find(([u]) => String(u).includes("/api/wishlist"))![1] as RequestInit).body as string)).toEqual({ card_id: "mtg:h-1", variant: "normal" });
    await userEvent.click(within(c1).getByRole("button", { name: "Accept this deck" }));
    await waitFor(() => expect(accepted).toEqual(["deck1"]));
    const acc = JSON.parse((fn.mock.calls.find(([u]) => String(u).includes("/accept"))![1] as RequestInit).body as string);
    expect(acc.cards).toEqual([{ stack_id: "c1", quantity: 1 }, { stack_id: "s2", quantity: 1 }]);   // free basics travel as basic_fill, not cards
    expect(acc.basic_fill).toEqual({ Plains: 10, Swamp: 20 });
  });

  it("offers only legal partners after the first pick", async () => {
    mockApi({ "/api/mtg-decks/commanders/c1/partners": [pick({ stack_id: "c2", name: "Thrasios, Triton Hero" })], "/api/mtg-decks/commanders": [pick()] });
    renderPage(<MtgPropose onAccepted={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "Pick Edgar Markov" }));
    expect(await screen.findByRole("button", { name: "Pair with Thrasios, Triton Hero" })).toBeInTheDocument();
  });
});

describe("MtgReport", () => {
  it("shows errors, role targets, curve and pips", () => {
    const rep = { counts, commanders: ["X"], identity: ["B"], errors: [msg("size", "83 / 100 cards: 17 to add")], warnings: [msg("lands", "41 lands")], info: [], roles: {}, targets,
      curve: [0, 2, 3, 0, 0, 0, 0, 1], pips: { B: 5 }, power: "mid" as const, ready: false, verdict: "Not ready: 83 / 100 cards" };
    renderPage(<MtgReport report={rep} estimate={{ value: null, unpriced: 2 }} />);
    expect(screen.getByText("83 / 100 cards: 17 to add")).toBeInTheDocument();
    expect(screen.getByText("ramp 7 / 10")).toBeInTheDocument();
    expect(screen.getByLabelText("Mana curve")).toHaveTextContent("7+");
    expect(screen.getByLabelText("Colour pips")).toHaveTextContent("B");
    expect(screen.getByText("no price")).toBeInTheDocument();
  });
});

describe("MtgDeckEditor", () => {
  const deck = { id: "d1", name: "Vamps", power: "mid", theme: null, notes: null, commanders: [{ stack_id: "c1", name: "Edgar Markov", image: null }], identity: ["R", "W", "B"],
    basic_fill: { Plains: 10 }, total: 12, ready: false, verdict: "Not ready", estimate: { value: 600, unpriced: 0 }, updated_at: "2026-11-26T00:00:00Z",
    cards: cand(1).cards.map((c) => ({ ...c, max: 1 })), report: { counts, commanders: ["Edgar Markov"], identity: ["R", "W", "B"], errors: [msg("size", "12 / 100 cards")], warnings: [], info: [],
      roles: {}, targets, curve: [0, 0, 0, 0, 0, 0, 1, 0], pips: {}, power: "mid", ready: false, verdict: "Not ready: 12 / 100 cards" } };
  const poolItem = { stack_id: "s9", card_id: "mtg:p-9", name: "Sol Ring", image: null, identity: [], free: 1, set: "T", number: "9", unit: 100, cmc: 1, role: "ramp", kind: "artifact", type: "Artifact", in_deck: false };

  it("groups cards, keeps the commander when adding, and sends free basics as basic_fill", async () => {
    const fn = mockApi({ "PUT /api/mtg-decks/d1/cards": deck, "PATCH /api/mtg-decks/d1": deck, "/api/mtg-decks/d1/pool": { identity: ["R", "W", "B"], total: 1, items: [poolItem] }, "/api/mtg-decks/d1": deck });
    renderPage(<MtgDeckEditor id="d1" onDissolved={() => {}} />);
    expect(await screen.findByLabelText("Commander")).toHaveTextContent("Edgar Markov");
    expect(screen.getByLabelText("Creatures")).toHaveTextContent("Vampire Nighthawk");
    expect(screen.getByLabelText("Lands")).toHaveTextContent("10 free");
    await userEvent.click(await screen.findByRole("button", { name: "Add Sol Ring" }));
    await waitFor(() => expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "PUT")).toBe(true));
    const put = JSON.parse((fn.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "PUT")![1] as RequestInit).body as string);
    expect(put).toEqual({ cards: [{ stack_id: "c1", quantity: 1 }, { stack_id: "s2", quantity: 1 }, { stack_id: "s9", quantity: 1 }], commanders: ["c1"], basic_fill: { Plains: 10 } });
    await userEvent.click(screen.getByRole("button", { name: "Increase Island basics" }));
    await waitFor(() => expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "PATCH")).toBe(true));
    expect(JSON.parse((fn.mock.calls.find(([, i]) => (i as RequestInit | undefined)?.method === "PATCH")![1] as RequestInit).body as string)).toEqual({ basic_fill: { Plains: 10, Island: 1 } });
  });
});
