import { beforeEach, describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Collection from "./Collection";

const summary: any = { cards: 3, distinct: 2, value: 9000, cost: 3000, pl: 2000, pl_ex_pulled: 1000, cost_missing: 0, cost_basis_cost: 3000,
  cost_basis_cost_ex_pulled: 3000, unpriced: 0, needs_price: 0, no_data: 0, ref_raw_value: 0, estimated: 0, by_source: {}, value_by_kind: {} };
const k = { ...summary, units: 3, stacks: 2 };
Object.assign(summary, { singles: k, slabs: k, own: { singles: { stacks: 1, units: 4, value: 8000, cost: 0, unpriced: 0 } } });

const cell = (value: number, net: number | null, over: object = {}) => ({ value, net, estimated: false, thin: false, sample_size: 4,
  price_kind: "sold", source: "altxyz", grade_key_used: "PSA9", match: "exact", ...over });
const up1 = { company: "PSA", fee: 2500, raw_unit: 1000, best_net: 16500, worth: true,
  grades: { "8": cell(4000, 500, { estimated: true, match: "lower", grade_key_used: "PSA7" }), "9": cell(9000, 5500), "10": cell(20000, 16500) } };
const up2 = { company: "PSA", fee: 2500, raw_unit: 5000, best_net: null, worth: false, grades: { "8": null, "9": null, "10": null } };
const row = (id: string, over: object = {}) => ({ id, card_id: `pokemon:a-${id}`, quantity: 1, language: "en", condition: "NM", grading: null, variant: null,
  card: { name: `Card ${id}`, number: "1", set: { name: "Base" }, images: {} }, value: 1000, cost: 500, pl: 500, price_kind: "market",
  needs_price: false, sources: {}, acquired: null, ...over });
const totals = { stacks: 2, cards: 2, value: 2000, cost: 1000, pl: 1000, pl_ex_pulled: 1000, cost_basis_cost: 1000, cost_basis_cost_ex_pulled: 1000,
  cost_missing: 0, needs_price: 0, unpriced: 0, worth_stacks: 1, grading_potential: 5500 };
const facets = { sets: [], rarities: [], types: [], languages: [], conditions: [], graders: [], grades: [] };
const grading = { company: "PSA", fee: 2500, min_net: 500 };

const setup = () => mockApi({
  "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/collection/facets": facets, "/api/collection/presets": [],
  "/api/collection": { items: [row("s1", { grade_upside: up1 }), row("s2", { grade_upside: up2 })], total: 2, totals, grading } });
const listCalls = (fn: ReturnType<typeof mockApi>) => fn.mock.calls.map((c) => String(c[0])).filter((u) => u.includes("/api/collection?"));
const params = (u: string) => Object.fromEntries(new URL(u).searchParams);

beforeEach(() => localStorage.clear());

const openFilters = () => userEvent.click(screen.getByRole("button", { name: /Filters/ }));

describe("Singles grading columns (Step 11)", () => {
  it("are on by default for Singles: PSA 8 / 9 / 10 + Best net, grader PSA, params sent", async () => {
    const fn = setup();
    renderPage(<Collection kind="singles" />);
    await screen.findByText("Card s1");
    for (const g of ["PSA 8", "PSA 9", "PSA 10", "Best net"]) expect(await screen.findByRole("columnheader", { name: g })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Grader" })).toHaveTextContent("PSA");
    await waitFor(() => expect(listCalls(fn).some((u) => params(u).grade_company === "PSA")).toBe(true));
    expect(screen.queryByLabelText("Show grading columns")).not.toBeInTheDocument();   // no switch any more
  });
  it("not offered on Slabs; Grid view sends no grading params", async () => {
    const fn = setup();
    const a = renderPage(<Collection kind="slabs" />);
    await screen.findByText("Card s1");
    expect(screen.queryByRole("columnheader", { name: "PSA 9" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Grader" })).not.toBeInTheDocument();
    a.unmount();
    localStorage.setItem("collection.view", "grid");
    fn.mockClear();
    renderPage(<Collection kind="singles" />);
    await screen.findByRole("list", { name: "Collection grid" });
    for (const u of listCalls(fn)) expect(params(u)).not.toHaveProperty("grade_company");
  });
  it("shows prices, net, ≈ and — (never the raw price) and the grading potential", async () => {
    setup();
    renderPage(<Collection kind="singles" />);
    const r1 = (await screen.findByText("Card s1")).closest("tr")!;
    expect(r1).toHaveTextContent("€90.00");
    expect(r1).toHaveTextContent("+€55.00");
    expect(within(r1).getAllByText("≈")).toHaveLength(1);   // grade 8 is a lower-grade estimate
    expect(within(r1).getByText("Worth grading")).toBeInTheDocument();
    expect(within(r1).getByText("+€55.00")).toHaveClass("text-accent");
    const r2 = screen.getByText("Card s2").closest("tr")!;
    expect(within(r2).getAllByText("—").length).toBeGreaterThanOrEqual(3);
    expect(r2).not.toHaveTextContent("€50.00");
    expect(screen.getByRole("status", { name: "Grading potential" })).toHaveTextContent("€55.00");
  });
  it("grader change refetches with grade_company; the fee in euros is sent as cents", async () => {
    const fn = setup();
    renderPage(<Collection kind="singles" />);
    await screen.findByText("Card s1");
    await userEvent.click(screen.getByRole("combobox", { name: "Grader" }));
    await userEvent.click(await screen.findByRole("option", { name: "BGS" }));
    await waitFor(() => expect(listCalls(fn).some((u) => params(u).grade_company === "BGS")).toBe(true));
    await openFilters();
    await userEvent.type(screen.getByLabelText("Grading cost per card (€)"), "30");
    await waitFor(() => expect(listCalls(fn).some((u) => params(u).grading_fee === "3000")).toBe(true));
  });
  it("preset Worth grading sets worth_grading + sort=upside", async () => {
    const fn = setup();
    renderPage(<Collection kind="singles" />);
    await screen.findByText("Card s1");
    await openFilters();
    await userEvent.click(screen.getByRole("button", { name: "Worth grading" }));
    await waitFor(() => expect(listCalls(fn).some((u) => params(u).worth_grading === "true" && params(u).sort === "upside")).toBe(true));
  });
  it("URL state round trip", async () => {
    const fn = setup();
    renderPage(<Collection kind="singles" />, "/?grade_company=CGC&grading_fee=12.5&worth_grading=true&sort=upside");
    await screen.findByText("Card s1");
    expect(listCalls(fn).some((u) => params(u).grade_company === "CGC" && params(u).grading_fee === "1250" && params(u).worth_grading === "true")).toBe(true);
  });
  it("drawer shows the three prices, raw price and fee", async () => {
    setup();
    renderPage(<Collection kind="singles" />);
    await userEvent.click(await screen.findByRole("button", { name: "Details for Card s1" }));
    const sec = await screen.findByRole("region", { name: "Grading upside" });
    expect(sec).toHaveTextContent("Raw copy €10.00");
    expect(sec).toHaveTextContent("grading cost €25.00");
    expect(sec).toHaveTextContent("PSA 8");
    expect(sec).toHaveTextContent("no PSA 8 price, using lower grade PSA7");
  });
});

describe("Singles table layout", () => {
  it("has no Details column, shows just the price in Value, and a Published column", async () => {
    setup();
    renderPage(<Collection kind="singles" />);
    const r1 = (await screen.findByText("Card s1")).closest("tr")!;
    expect(screen.queryByRole("columnheader", { name: "Details" })).not.toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: /Published/ })).toBeInTheDocument();
    expect(within(r1).queryByText("market")).not.toBeInTheDocument();
    expect(within(r1).getByText("Not published")).toBeInTheDocument();
  });
  it("Published column shows the platform; own rows show Not for sale; sort=published", async () => {
    const fn = mockApi({
      "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/collection/facets": facets, "/api/collection/presets": [],
      "/api/collection": { items: [row("s1", { sale: { status: "listed", listings: [{ platform: "vinted", asking_price: 500, currency: "EUR" }], copies: { "1": "listed" } } }),
        row("s2", { ownership: "own" })], total: 2, totals, grading } });
    renderPage(<Collection kind="singles" />);
    const r1 = (await screen.findByText("Card s1")).closest("tr")!;
    expect(within(r1).getByText("Published · Vinted")).toBeInTheDocument();
    expect(within(screen.getByText("Card s2").closest("tr")!).getByText("Not for sale")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("columnheader", { name: /Published/ }).querySelector("button")!);
    await waitFor(() => expect(listCalls(fn).some((u) => params(u).sort === "published")).toBe(true));
  });
  it("filters are behind a Filters button, with the count of active ones", async () => {
    setup();
    renderPage(<Collection kind="singles" />);
    await screen.findByText("Card s1");
    expect(screen.queryByRole("combobox", { name: "Set" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Search owned")).toBeInTheDocument();
    await openFilters();
    expect(screen.getByRole("combobox", { name: "Set" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Published" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Sale status" })).not.toBeInTheDocument();
  });
});
