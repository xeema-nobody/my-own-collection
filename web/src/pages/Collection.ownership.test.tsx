import { beforeEach, describe, expect, it } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import Collection from "./Collection";

const summary = { cards: 2, distinct: 1, value: 5000, cost: 3000, pl: 2000, pl_ex_pulled: 2000, cost_missing: 0, cost_basis_cost: 3000, cost_basis_cost_ex_pulled: 3000,
  unpriced: 0, needs_price: 0, no_data: 0, ref_raw_value: 0, estimated: 0, by_source: {}, value_by_kind: {}, own: { stacks: 1, cards: 4, value: 8000, unpriced: 0 } };

// Step 10D: the per-kind blocks of /summary, derived from the headline fields of the fixture above
const withKinds = (s: any) => { const k = { ...s, units: s.cards, stacks: s.distinct }; return Object.assign(s, { singles: k, slabs: k, own: { ...(s.own ?? {}), singles: { stacks: 1, units: 4, value: 8000, cost: 0, unpriced: 0 } } }); };
withKinds(summary);
const row = (id: string, over: object = {}) => ({ id, card_id: `pokemon:a-${id}`, quantity: 2, language: "en", condition: "NM", grading: null, variant: null, ownership: "selling",
  card: { name: `Card ${id}`, number: "1", set: { name: "Base" }, images: {} }, value: 5000, cost: 3000, pl: 2000, price_kind: "market",
  needs_price: false, sources: {}, acquired: null, ...over });
const totals = { stacks: 1, cards: 2, value: 5000, cost: 3000, pl: 2000, pl_ex_pulled: 2000, cost_basis_cost: 3000, cost_basis_cost_ex_pulled: 3000, cost_missing: 0, needs_price: 0, unpriced: 0 };
const facets = { sets: [], rarities: [], types: [], languages: [], conditions: [], graders: [], grades: [] };
const setup = (items: object[]) => mockApi({
  "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/collection/facets": facets, "/api/collection/presets": [], "/api/scan/status": { enabled: false },
  "/api/collection/s1/history": [], "/api/collection/s1/photos": [], "/api/publish/queue": [],
  "/api/collection": { items, total: items.length, totals } });

beforeEach(() => localStorage.clear());

describe("Collection ownership", () => {
  it("lists Selling by default and sends the ownership param from the switch", async () => {
    const fn = setup([row("s1")]);
    const user = userEvent.setup();
    renderPage(<Collection />);
    await screen.findByText("Card s1");
    const q = () => new URL(String(fn.mock.calls.filter((c) => String(c[0]).includes("/api/collection?")).at(-1)![0])).searchParams.get("ownership");
    expect(q()).toBe("selling");
    expect(screen.getByText("Singles stock value")).toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Own" }));
    await screen.findByText("Singles value");
    expect(q()).toBe("own");
  });

  it("an own row carries an Own badge, offers Move to Selling and no sale panel", async () => {
    setup([row("s1", { ownership: "own" })]);
    const user = userEvent.setup();
    renderPage(<Collection />, "/?ownership=own");
    const r = (await screen.findByText("Card s1")).closest("tr")!;
    expect(within(r).getByText("Own")).toBeInTheDocument();
    await user.click(within(r).getByRole("button", { name: /Details for/ }));
    expect(await screen.findByText(/cannot be put on a sale list/)).toBeInTheDocument();
    expect(screen.getByRole("form", { name: "Move to Selling" })).toBeInTheDocument();
    expect(screen.queryByText("Edit sale")).not.toBeInTheDocument();
  });

  it("a selling row keeps the sale panel and offers Move to Own", async () => {
    setup([row("s1")]);
    const user = userEvent.setup();
    renderPage(<Collection />);
    const r = (await screen.findByText("Card s1")).closest("tr")!;
    await user.click(within(r).getByRole("button", { name: /Details for/ }));
    expect(await screen.findByRole("form", { name: "Move to Own" })).toBeInTheDocument();
    expect(screen.queryByText(/cannot be put on a sale list/)).not.toBeInTheDocument();
  });

  it("bulk bar hides Sale status and Listing pack when an own row is picked", async () => {
    setup([row("s1"), row("s2", { ownership: "own" })]);
    const user = userEvent.setup();
    renderPage(<Collection />, "/?ownership=all");
    await screen.findByText("Card s1");
    await user.click(screen.getByLabelText(/Select Card s1/));
    expect(screen.getByRole("button", { name: "Sale status" })).toBeInTheDocument();
    await user.click(screen.getByLabelText(/Select Card s2/));
    expect(screen.queryByRole("button", { name: "Sale status" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Listing pack" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move to Own" })).toBeInTheDocument();
  });
});
