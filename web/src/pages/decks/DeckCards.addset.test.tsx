import { beforeEach, describe, expect, it } from "vitest";
import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../../test/utils";
import DeckCards from "./DeckCards";
import { defaultVariant } from "../../components/deck/AddFromSet";

const card = (n: number, over: object = {}) => ({ id: `pokemon:vv-${n}`, name: `Card ${n}`, number: String(n), rarity: "Common", language: "en", variants: [], images: {}, ...over });
const setup = () => mockApi({
  "/api/deck-cards/facets": { sets: [], rarities: [], types: [], languages: [], supertypes: [] }, "/api/scan/status": { enabled: false },
  "/api/deck-cards/set-counts": { "pokemon:vv-2": 5 },
  "POST /api/deck-cards/bulk-add": { added_cards: 2, added_copies: 6, stacks: 2 },
  "/api/deck-cards": { total: 0, items: [], pool: { stacks: 0, cards: 0, value: 0, unpriced: 0 } },
  "/api/sets": [{ external_id: "swsh4", name: "Vivid Voltage", release_date: "2020-11-13" }, { external_id: "base1", name: "Base", release_date: "1999-01-09" }],
  "/api/cards": { total: 3, page: 1, page_size: 20, items: [card(1), card(2), card(3, { variants: ["normal", "reverse"] })] } });

beforeEach(() => localStorage.clear());

describe("Add from set", () => {
  it("a click anywhere on the row toggles it; the stepper does not", async () => {
    setup();
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    await user.click(await screen.findByRole("button", { name: "Add from set" }));
    await user.type(await screen.findByLabelText("Find set"), "vivid");
    await user.click(await screen.findByText("Vivid Voltage"));
    await user.click(await screen.findByText("Card 1"));
    expect(screen.getByLabelText("Tick Card 1 1")).toBeChecked();
    expect(screen.getByText("1 card, 1 copy")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Increase copies Card 1 1" }));
    expect(screen.getByLabelText("Tick Card 1 1")).toBeChecked();
    expect(screen.getByText("1 card, 2 copies")).toBeInTheDocument();
    await user.click(screen.getByTestId("row-1"));
    expect(screen.getByLabelText("Tick Card 1 1")).not.toBeChecked();
    await user.click(screen.getByLabelText("Tick Card 2 2"));
    expect(screen.getByLabelText("Tick Card 2 2")).toBeChecked();
  });

  it("sends nothing until confirm, then one bulk request with ticked cards and copies", async () => {
    const fn = setup();
    const user = userEvent.setup();
    renderPage(<DeckCards />, "/deck-cards");
    await user.click(await screen.findByRole("button", { name: "Add from set" }));
    await user.type(await screen.findByLabelText("Find set"), "vivid");
    await user.click(await screen.findByText("Vivid Voltage"));
    expect(await screen.findByText("Card 1")).toBeInTheDocument();
    expect(await screen.findByText("in deck cards: 5")).toBeInTheDocument();
    await user.click(screen.getByLabelText("Tick Card 1 1"));
    await user.click(screen.getByLabelText("Tick Card 3 3"));
    await user.click(screen.getByRole("button", { name: "Increase copies for all" }));
    await user.click(screen.getByRole("button", { name: "Increase copies for all" }));
    await user.click(screen.getByRole("button", { name: "Apply to ticked" }));
    expect(screen.getByText("2 cards, 6 copies")).toBeInTheDocument();
    expect(screen.getByLabelText("Variant Card 3 3")).toBeInTheDocument();
    expect(fn.mock.calls.some(([, i]) => (i as RequestInit | undefined)?.method === "POST")).toBe(false);
    await user.click(screen.getByRole("button", { name: "Add to Deck cards" }));
    await waitFor(() => expect(fn.mock.calls.filter(([u]) => String(u).includes("/bulk-add"))).toHaveLength(1));
    const call = fn.mock.calls.find(([u]) => String(u).includes("/bulk-add"))!;
    expect(JSON.parse((call[1] as RequestInit).body as string).items).toEqual([
      { card_id: "pokemon:vv-1", variant: null, language: "en", quantity: 3, ownership: "selling", place_id: null },
      { card_id: "pokemon:vv-3", variant: "normal", language: "en", quantity: 3, ownership: "selling", place_id: null }]);
    expect(await screen.findByText(/Added 6 copies of 2 cards/)).toBeInTheDocument();
  });

  it("default variant: normal, else holofoil, else reverseHolofoil", () => {
    expect(defaultVariant(["reverseHolofoil", "normal"])).toBe("normal");
    expect(defaultVariant(["reverseHolofoil", "holofoil"])).toBe("holofoil");
    expect(defaultVariant(["reverseHolofoil"])).toBe("reverseHolofoil");
    expect(defaultVariant(["1stEditionHolofoil", "unlimitedHolofoil"])).toBe("1stEditionHolofoil");
    expect(defaultVariant([])).toBe("");
  });

  it("a missing small image falls back to the large one", async () => {
    mockApi({ "/api/deck-cards/facets": { sets: [], rarities: [], types: [], languages: [], supertypes: [] }, "/api/scan/status": { enabled: false },
      "/api/deck-cards/set-counts": {}, "/api/deck-cards": { total: 0, items: [], pool: { stacks: 0, cards: 0, value: 0, unpriced: 0 } },
      "/api/sets": [{ external_id: "swsh4", name: "Vivid Voltage", release_date: "2020-11-13" }],
      "/api/cards": { total: 1, page: 1, page_size: 20, items: [card(1, { images: { small: "https://x/s.webp", large: "https://x/l.webp" }, set: { id: "swsh4" } })] } });
    const user = userEvent.setup();
    const { container } = renderPage(<DeckCards />, "/deck-cards");
    await user.click(await screen.findByRole("button", { name: "Add from set" }));
    await user.click(await screen.findByText("Vivid Voltage"));
    await screen.findByText("Card 1");
    const img = () => container.ownerDocument.querySelector("img[src^='https://x/']") as HTMLImageElement;
    expect(img().src).toBe("https://x/s.webp");
    fireEvent.error(img());
    await waitFor(() => expect(img().src).toBe("https://x/l.webp"));
  });
});
