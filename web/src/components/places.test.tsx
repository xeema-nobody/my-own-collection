import { beforeEach, describe, expect, it } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import { groupOf, loadPlace, placeOptions, savePlace, usePlacePick } from "../lib/place";
import { toApiQuery, COLLECTION_DEFAULTS } from "../lib/collectionList";
import type { PlaceType } from "../lib/api";
import PlaceChips from "./PlaceChips";
import PlacePicker from "./PlacePicker";
import { BulkMoveToPlace } from "./MoveToPlace";
import Places from "../pages/collection/Places";

beforeEach(() => localStorage.clear());

const P = (id: string, name: string, parent: string | null, path: string, type: PlaceType = "box") => ({ id, name, type, parent_id: parent, note: null, path, depth: path.split(" / ").length - 1 });
const PLACES = [P("b1", "Big box", null, "Big box"), P("k1", "Binder 1", "b1", "Big box / Binder 1", "binder"), P("b2", "Shelf", null, "Shelf")];
const bucket = (copies: number, value = copies * 100) => ({ copies, stacks: copies ? 1 : 0, value, unpriced: 0 });

describe("place helpers", () => {
  it("orders options as a tree, indented, and remembers the add-form pick", () => {
    expect(placeOptions(PLACES).map((o) => o.label)).toEqual(["Big box (box)", "· Binder 1 (binder)", "Shelf (box)"]);
    expect(loadPlace()).toBe("");
    savePlace("k1");
    expect(loadPlace()).toBe("k1");
    savePlace("");
    expect(localStorage.getItem("moc.place")).toBeNull();
  });
  it("groups a row under the place holding most of its copies", () => {
    expect(groupOf({})).toBe("No place");
    expect(groupOf({ places: [{ path: "A", quantity: 1 }, { path: "B", quantity: 3 }] })).toBe("B");
  });
  it("group by place sorts by place and is not sent as its own param", () => {
    const q = toApiQuery({ ...COLLECTION_DEFAULTS, group: "place", sort: "value" }) as Record<string, string>;
    expect(q.sort).toBe("place");
    expect(q.order).toBe("asc");
    expect("group" in q).toBe(false);
    expect(toApiQuery({ ...COLLECTION_DEFAULTS, place: "none" })).toMatchObject({ place: "none", sort: "added" });
  });
});

describe("PlaceChips", () => {
  it("shows the place, the copies per place and what is not placed", () => {
    renderPage(<PlaceChips i={{ quantity: 4, unplaced: 1, places: [{ place_id: "k1", path: "Big box / Binder 1", quantity: 2 }, { place_id: "b2", path: "Shelf", quantity: 1 }] }} />);
    expect(screen.getByText("2× Binder 1")).toHaveAttribute("title", "Big box / Binder 1");
    expect(screen.getByText("1× Shelf")).toBeInTheDocument();
    expect(screen.getByText("1 no place")).toBeInTheDocument();
  });
  it("says no place when nothing is placed", () => {
    renderPage(<PlaceChips i={{ quantity: 1, places: [] }} />);
    expect(screen.getByText("no place")).toBeInTheDocument();
  });
});

function Pick() {
  const [p, set] = usePlacePick();
  return <><PlacePicker value={p} onChange={set} /><span data-testid="v">{p}</span></>;
}
describe("PlacePicker", () => {
  it("lists the tree plus No place and remembers the choice", async () => {
    mockApi({ "/api/places": PLACES });
    const user = userEvent.setup();
    renderPage(<Pick />);
    await user.click(await screen.findByRole("combobox", { name: "Place" }));
    expect((await screen.findAllByRole("option")).map((o) => o.textContent)).toEqual(["No place", "Big box (box)", "· Binder 1 (binder)", "Shelf (box)"]);
    await user.click(screen.getByRole("option", { name: "· Binder 1 (binder)" }));
    expect(localStorage.getItem("moc.place")).toBe("k1");
    expect(screen.getByTestId("v")).toHaveTextContent("k1");
  });
  it("a remembered place that no longer exists reads as No place", async () => {
    savePlace("gone");
    mockApi({ "/api/places": PLACES });
    renderPage(<Pick />);
    expect(await screen.findByRole("combobox", { name: "Place" })).toHaveTextContent("No place");
  });
});

describe("BulkMoveToPlace", () => {
  it("sends one move per stack with its chosen copy count", async () => {
    let done = false;
    const fn = mockApi({ "/api/places": PLACES,
      "POST /api/places/move": { place_id: "k1", moved: 2, failed: 0, copies: 4, results: [{ id: "s1", ok: true, moved: 3 }, { id: "s2", ok: true, moved: 1 }] } });
    const user = userEvent.setup();
    renderPage(<BulkMoveToPlace source="collection" onDone={() => { done = true; }} rows={[{ id: "s1", quantity: 4, name: "Pidgey" }, { id: "s2", quantity: 1, name: "Rattata" }]} />);
    await user.click(screen.getByRole("button", { name: "Move to place" }));
    await user.click(await screen.findByRole("combobox", { name: "Move to" }));
    await user.click(await screen.findByRole("option", { name: "· Binder 1 (binder)" }));
    await user.click(screen.getByRole("button", { name: "Decrease copies of Pidgey" }));      // 4 -> 3 (split)
    await user.click(screen.getByRole("button", { name: "Move" }));
    await waitFor(() => expect(done).toBe(true));
    const call = fn.mock.calls.find(([u]) => String(u).endsWith("/api/places/move"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({
      source: "collection", moves: [{ id: "s1", quantity: 3 }, { id: "s2", quantity: 1 }], place_id: "k1" });
  });
  it("with No place it takes the copies out of their places and shows a row error", async () => {
    mockApi({ "/api/places": PLACES,
      "POST /api/places/move": { place_id: null, moved: 0, failed: 1, copies: 0, results: [{ id: "d1", ok: false, error: "nothing to move: the copies are already there" }] } });
    const user = userEvent.setup();
    renderPage(<BulkMoveToPlace source="deck" rows={[{ id: "d1", quantity: 1, name: "Energy" }]} />);
    await user.click(screen.getByRole("button", { name: "Move to place" }));
    await user.click(await screen.findByRole("button", { name: "Take out of place" }));
    expect(await screen.findByText("nothing to move: the copies are already there")).toBeInTheDocument();
  });
});

describe("Places page", () => {
  const WHERE = { ownership: "all", totals: { copies: 9, value: 900, unpriced: 0 }, no_place: bucket(2),
    places: [
      { ...PLACES[0], direct: bucket(3), total: bucket(7) },
      { ...PLACES[1], direct: bucket(4), total: bucket(4) },
      { ...PLACES[2], direct: bucket(0), total: bucket(0) }] };
  const CARDS = { place_id: "b1", total: 1, copies: 3, value: 300, unpriced: 0, items: [
    { source: "collection", id: "s1", quantity: 5, here: 3, ownership: "own", value: 300, places: [{ place_id: "b1", path: "Big box", quantity: 3 }, { place_id: "b2", path: "Shelf", quantity: 2 }],
      card: { _id: "c1", name: "Pidgey", number: "16", set: { name: "Base" } } }] };

  it("shows the tree with counts and value, and the cards of the selected place", async () => {
    const fn = mockApi({ "/api/places/where": WHERE, "/api/places/rules": [], "/api/places/proposals": { total: 0, copies: 0, items: [] },
      "/api/places/b1/cards": CARDS, "/api/places/none/cards": { ...CARDS, place_id: "none", items: [] }, "/api/places": PLACES, "/api/sets": [] });
    const user = userEvent.setup();
    renderPage(<Places />);
    const tree = await screen.findByRole("list", { name: "Places tree" });
    expect(within(tree).getByText("Big box")).toBeInTheDocument();
    expect(within(tree).getByText("7 copies · €7.00")).toBeInTheDocument();        // subtree total
    expect(within(tree).getByText("No place")).toBeInTheDocument();
    expect(await screen.findByText(/No copies sit in this place/)).toBeInTheDocument();   // starts on "No place" with nothing
    await user.click(within(tree).getByText("Big box"));
    expect(await screen.findByText("Pidgey")).toBeInTheDocument();
    expect(screen.getAllByText("Own").length).toBeGreaterThan(1);                  // switch + the row badge
    expect(screen.getByText("2× Shelf")).toBeInTheDocument();                      // the other place of the same stack
    expect(fn.mock.calls.some(([u]) => String(u).includes("/api/places/b1/cards"))).toBe(true);
  });

  it("collapses a branch and re-queries by ownership", async () => {
    const fn = mockApi({ "/api/places/where": WHERE, "/api/places/rules": [], "/api/places/proposals": { total: 0, copies: 0, items: [] },
      "/api/places/none/cards": { ...CARDS, place_id: "none", items: [] }, "/api/places": PLACES, "/api/sets": [] });
    const user = userEvent.setup();
    renderPage(<Places />);
    const tree = await screen.findByRole("list", { name: "Places tree" });
    expect(within(tree).getByText("Binder 1")).toBeInTheDocument();
    await user.click(within(tree).getByRole("button", { name: "Collapse Big box" }));
    expect(within(tree).queryByText("Binder 1")).not.toBeInTheDocument();
    await user.click(screen.getByRole("radio", { name: "Own" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).includes("/api/places/where?ownership=own"))).toBe(true));
  });

  it("adds a place under the chosen parent", async () => {
    const fn = mockApi({ "/api/places/where": WHERE, "/api/places/rules": [], "/api/places/proposals": { total: 0, copies: 0, items: [] },
      "/api/places/none/cards": { ...CARDS, place_id: "none", items: [] }, "POST /api/places": PLACES[0], "/api/places": PLACES, "/api/sets": [] });
    const user = userEvent.setup();
    renderPage(<Places />);
    await user.click(await screen.findByRole("button", { name: "Add place" }));
    await user.type(screen.getByLabelText("Name"), "Binder 2");
    await user.click(within(screen.getByRole("form", { name: "Add place" })).getByRole("button", { name: "Add place" }));
    await waitFor(() => expect(fn.mock.calls.some(([u, i]) => String(u).endsWith("/api/places") && (i as RequestInit)?.method === "POST")).toBe(true));
    const call = fn.mock.calls.find(([u, i]) => String(u).endsWith("/api/places") && (i as RequestInit)?.method === "POST")!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ name: "Binder 2", type: "box", parent_id: null });
  });

  it("lists proposals and places one stack on request", async () => {
    const fn = mockApi({ "/api/places/where": WHERE, "/api/places/rules": [{ set_id: "a", set_name: "Alpha", place_id: "b1", path: "Big box" }],
      "/api/places/proposals/apply": { stacks: 1, copies: 2 },
      "/api/places/proposals": { total: 1, copies: 2, items: [{ key: "collection:s1", source: "collection", id: "s1", unplaced: 2, place_id: "b1", path: "Big box", ownership: "selling",
        card: { name: "Pidgey", number: "16", set: { name: "Alpha" } } }] },
      "/api/places/none/cards": { ...CARDS, place_id: "none", items: [] }, "/api/places": PLACES, "/api/sets": [] });
    const user = userEvent.setup();
    renderPage(<Places />);
    await user.click(await screen.findByText("Proposed placements"));
    await user.click(await screen.findByRole("button", { name: "Place Pidgey" }));
    await waitFor(() => expect(fn.mock.calls.some(([u]) => String(u).includes("/proposals/apply"))).toBe(true));
    const call = fn.mock.calls.find(([u]) => String(u).includes("/proposals/apply"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string)).toEqual({ keys: ["collection:s1"] });
  });
});
