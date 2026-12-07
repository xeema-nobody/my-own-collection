import { describe, expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mockApi, renderPage } from "../test/utils";
import OwnedBadge from "./OwnedBadge";
import Sets from "../pages/catalog/Sets";

const W = (o: object = {}) => ({ source: "collection" as const, id: "1", quantity: 1, grader: null, grade: null, places: [{ place_id: "k1", path: "Big box / Binder 1", quantity: 1 }], unplaced: 0, ...o });

describe("OwnedBadge", () => {
  it("shows own copies with where they sit, incl. a slab grade", () => {
    renderPage(<OwnedBadge i={{ ownership: "selling", own: { copies: 2, where: [W(), W({ grader: "PSA", grade: "9", places: [], unplaced: 1 })] } }} />);
    expect(screen.getByText("Own ×2")).toBeInTheDocument();
    expect(screen.getByText("Binder 1")).toHaveAttribute("title", "Big box / Binder 1");
    expect(screen.getByText(/PSA 9/)).toBeInTheDocument();
    expect(screen.getByText(/no place/)).toBeInTheDocument();
  });
  it("says not in own for a selling row without an own twin", () => {
    renderPage(<OwnedBadge i={{ ownership: "selling", own: null }} />);
    expect(screen.getByLabelText("Not in own collection")).toBeInTheDocument();
  });
  it("renders nothing for own rows or when the API sent no field", () => {
    const a = renderPage(<OwnedBadge i={{ ownership: "own", own: null }} />);
    expect(a.container).toBeEmptyDOMElement();
    const b = renderPage(<OwnedBadge i={{ ownership: "selling" }} />);
    expect(b.container).toBeEmptyDOMElement();
  });
});

const SET = { set_id: "a", name: "Alpha", release_date: null, official_total: 10, language: "en", base_total: 10, base_owned: 4, secret_total: 2, secret_owned: 1, copies: 5 };
const CARDS = { set_id: "a", name: "Alpha", official_total: 10, scope: "all", show: "missing", total: 12, owned: 5,
  cards: [{ id: "pokemon:a-3", name: "Pika", number: "3", rarity: "Rare", images: null, kind: "base", owned: false, copies: 0, where: [] },
          { id: "pokemon:a-11", name: "Secret Pika", number: "11", rarity: "Secret", images: null, kind: "secret", owned: true, copies: 1, where: [W({ grader: "PSA", grade: "10" })] }] };

describe("Sets page", () => {
  it("lists sets with base and secret progress and opens the missing cards", async () => {
    mockApi({ "/api/completion/sets/a": CARDS, "/api/completion/sets": [SET, { ...SET, set_id: "b", name: "Beta", copies: 0, base_owned: 0, secret_owned: 0 }] });
    renderPage(<Sets />);
    expect(await screen.findByText("Alpha")).toBeInTheDocument();
    expect(screen.queryByText("Beta")).not.toBeInTheDocument();           // only sets with own cards by default
    expect(screen.getByLabelText("Base 4 of 10")).toBeInTheDocument();
    expect(screen.getByLabelText("Secret 1 of 2")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Alpha" }));
    expect(await screen.findByText("5 of 12 owned (42%)")).toBeInTheDocument();
    expect(screen.getByText("Pika")).toBeInTheDocument();
    expect(screen.getByText("missing")).toBeInTheDocument();
    expect(screen.getByText("Own ×1")).toBeInTheDocument();
    expect(screen.getByText(/PSA 10/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("secret")).toBeInTheDocument());
  });
});
