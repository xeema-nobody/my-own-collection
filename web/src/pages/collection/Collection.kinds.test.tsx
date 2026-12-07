import { beforeEach, describe, expect, it } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import Collection, { type ListKind } from "./Collection";
import LegacyCollection from "./LegacyCollection";
import { Route, Routes, useLocation } from "react-router-dom";

const blk = { stacks: 2, units: 3, value: 7000, cost: 1000, unpriced: 0, cost_missing: 0, pl: 500, pl_ex_pulled: 500, cost_basis_cost: 1000, cost_basis_cost_ex_pulled: 1000, needs_price: 0, estimated: 0, ref_raw_value: 0 };
const summary = { cards: 0, distinct: 0, value: 0, cost: 0, pl: null, cost_missing: 0, unpriced: 0, needs_price: 0, estimated: 0, ref_raw_value: 0,
  slabs: blk, singles: blk, sealed: blk, other: blk, own: { slabs: blk, singles: blk, sealed: blk, other: { ...blk, value: 900 } } };
const row = { id: "s1", card_id: "other:pokemon:sleeves", quantity: 3, language: "en", condition: "NM", grading: null, variant: null, ownership: "selling",
  card: { name: "Sleeves", number: "", kind: "other", set: { name: "Other" }, images: {} }, value: 1500, cost: null, pl: null, price_kind: "manual", needs_price: false, sources: {}, acquired: null };
const facets = { sets: [], rarities: [], types: [], languages: [], conditions: [], graders: [], grades: [] };
const setup = () => mockApi({ "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/collection/facets": facets, "/api/collection/presets": [],
  "/api/scan/status": { enabled: false }, "/api/others": [], "/api/collection": { items: [row], total: 1, totals: { stacks: 1, cards: 3, value: 1500, cost: 0, pl: null, cost_missing: 1 } } });
const calls = (fn: any) => fn.mock.calls.map((c: any[]) => String(c[0]));

beforeEach(() => localStorage.clear());

describe("Collection by kind (10D)", () => {
  it.each<[ListKind, string]>([["slabs", "Slabs"], ["singles", "Singles"], ["sealed", "Sealed"], ["other", "Others"]])("%s page titles itself and asks for its kind", async (kind, title) => {
    const fn = setup();
    renderPage(<Collection kind={kind} />);
    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    await screen.findByText("Sleeves");
    const url = new URL(calls(fn).find((u: string) => u.includes("/api/collection?"))!);
    expect(url.searchParams.get("kind")).toBe(kind);
    expect(url.searchParams.get("ownership")).toBe("selling");
    expect(calls(fn).some((u: string) => u.includes(`/api/collection/facets?kind=${kind}`))).toBe(true);
  });
  it.each<ListKind>(["slabs", "singles", "sealed", "other"])("%s has the Own | Selling switch that sets ownership", async (kind) => {
    const fn = setup();
    renderPage(<Collection kind={kind} />);
    await screen.findByText("Sleeves");
    await userEvent.setup().click(screen.getByRole("radio", { name: "Own" }));
    await screen.findByText("Sleeves");
    const last = calls(fn).filter((u: string) => u.includes("/api/collection?")).at(-1)!;
    expect(new URL(last).searchParams.get("ownership")).toBe("own");
    expect(new URL(last).searchParams.get("kind")).toBe(kind);
  });
  it("only slabs filter by grader and grade, only singles by condition", async () => {
    setup();
    const a = renderPage(<Collection kind="slabs" />);
    await screen.findByText("Sleeves");
    await userEvent.click(screen.getByRole("button", { name: /Filters/ }));
    expect(screen.getByRole("combobox", { name: "Grader" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Grade" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Condition" })).not.toBeInTheDocument();
    a.unmount();
    setup();
    renderPage(<Collection kind="singles" />);
    await screen.findByText("Sleeves");
    await userEvent.click(screen.getByRole("button", { name: /Filters/ }));
    expect(screen.getByRole("combobox", { name: "Condition" })).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Grade" })).not.toBeInTheDocument();   // the Grader here is the grading-columns picker
  });
  it("Others adds a manual item with a price per unit", async () => {
    const posted: any[] = [];
    mockApi({ "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/collection/facets": facets, "/api/collection/presets": [],
      "/api/places": [], "/api/collection": { items: [], total: 0 }, "POST /api/others": (init?: RequestInit) => { posted.push(JSON.parse(String(init?.body))); return { id: "x" }; } });
    renderPage(<Collection kind="other" />);
    await userEvent.click(await screen.findByRole("button", { name: "Add item" }));
    await userEvent.type(await screen.findByLabelText("Name"), "Dice");
    await userEvent.type(screen.getByLabelText("Price per unit"), "2,5");
    await userEvent.click(screen.getByRole("button", { name: "Add to collection" }));
    expect(posted[0]).toMatchObject({ name: "Dice", unit_price: 250, quantity: 1, ownership: "selling" });
  });
});

function Where() { const l = useLocation(); return <div data-testid="where">{l.pathname + l.search}</div>; }
const legacy = (url: string) => renderPage(<Routes><Route path="/collection" element={<LegacyCollection />} /><Route path="*" element={<Where />} /></Routes>, url);

describe("/collection redirect", () => {
  it("goes to Singles and keeps the filters", async () => {
    legacy("/collection?sort=value&ownership=own");
    expect((await screen.findByTestId("where")).textContent).toBe("/singles?sort=value&ownership=own");
  });
  it("graded=true goes to Slabs and drops the graded flag", async () => {
    legacy("/collection?graded=true&grader=PSA");
    expect((await screen.findByTestId("where")).textContent).toBe("/slabs?grader=PSA");
  });
  it("kind=sealed goes to Sealed", async () => {
    legacy("/collection?kind=sealed&place=abc");
    expect((await screen.findByTestId("where")).textContent).toBe("/sealed?place=abc");
  });
  it("sealed Magic product: drawer has the unit price box; Pokémon sealed does not", async () => {
    const sealedRow = (tcg: string) => ({ ...row, card_id: `sealed:${tcg}:en:x:booster_box`, value: null, price_kind: null,
      card: { name: "X Booster Box", number: "", kind: "sealed", tcg, set: { name: "X", ref_id: "x" }, images: {} } });
    for (const [tcg, shown] of [["mtg", true], ["pokemon", false]] as const) {
      mockApi({ "/api/collection/summary": summary, "/api/dashboard/history": [], "/api/collection/facets": facets, "/api/collection/presets": [],
        "/api/scan/status": { enabled: false }, "/api/collection": { items: [sealedRow(tcg)], total: 1, totals: { stacks: 1, cards: 3, value: 0, cost: 0, pl: null, cost_missing: 1 } } });
      const u = userEvent.setup();
      const { unmount } = renderPage(<Collection kind="sealed" />);
      await u.click(await screen.findByRole("button", { name: "Details for X Booster Box" }));
      await screen.findByRole("heading", { name: "Where" });
      expect(!!screen.queryByLabelText("Unit price (€)")).toBe(shown);
      // scraped-price buttons only make sense for Pokémon sealed; Create alert stays for both
      expect(!!screen.queryByRole("button", { name: "Fetch prices for this stack" })).toBe(!shown);
      expect(!!screen.queryByRole("button", { name: "Open product (prices, matches)" })).toBe(!shown);
      expect(screen.getByRole("button", { name: /Create alert/ })).toBeInTheDocument();
      unmount();
    }
  });
});

describe("?add= flags (20G)", () => {
  it.each<[ListKind, string, string]>([["sealed", "sealed", "Add sealed product"], ["other", "other", "Add item"], ["singles", "scan", "Add by scanning"]])(
    "%s page opens its dialog for ?add=%s and drops the flag", async (kind, flag, title) => {
      setup();
      const seen: string[] = [];
      const Where = () => { seen.push(useLocation().search); return null; };
      renderPage(<><Collection kind={kind} /><Where /></>, `/x?add=${flag}`);
      expect(await screen.findByRole("dialog", { name: title })).toBeInTheDocument();
      expect(seen.at(-1)).not.toContain("add=");
    });
  it("a flag of another page does nothing", async () => {
    setup();
    renderPage(<Collection kind="slabs" />, "/x?add=sealed");
    await screen.findByText("Sleeves");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
