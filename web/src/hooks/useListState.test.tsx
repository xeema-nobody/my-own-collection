import { describe, expect, it } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { useListState } from "./useListState";

const DEFAULTS = { q: "", sort: "added", order: "", page: "1" };
const dirOf = (sort: string, order: string): "asc" | "desc" => (order ? (order as "asc" | "desc") : ["added", "value"].includes(sort) ? "desc" : "asc");
const setup = (url = "/") => renderHook(() => ({ s: useListState(DEFAULTS, dirOf), loc: useLocation() }),
  { wrapper: ({ children }: { children: ReactNode }) => <MemoryRouter initialEntries={[url]}>{children}</MemoryRouter> });

describe("useListState (20E)", () => {
  it("reads the URL over the defaults and derives the direction", () => {
    const { result } = setup("/?q=pika&sort=name");
    expect(result.current.s.f).toEqual({ q: "pika", sort: "name", order: "", page: "1" });
    expect(result.current.s.dir).toBe("asc");
    expect(setup("/").result.current.s.dir).toBe("desc");           // "added" sorts newest first
    expect(setup("/?order=asc").result.current.s.dir).toBe("asc");
  });
  it("the same column flips the direction, another column starts at its default and clears the order", () => {
    const { result } = setup();
    act(() => result.current.s.sortBy("added"));
    expect(result.current.loc.search).toBe("?order=asc");
    act(() => result.current.s.sortBy("added"));
    expect(result.current.loc.search).toBe("?order=desc");          // an explicit order is kept even when it equals the column default
    act(() => result.current.s.sortBy("name"));
    expect(result.current.loc.search).toBe("?sort=name");
    expect(result.current.s.dir).toBe("asc");
    act(() => result.current.s.sortBy("name"));
    expect(result.current.loc.search).toBe("?sort=name&order=desc");
  });
  it("any change goes back to page 1, an empty key does nothing", () => {
    const { result } = setup("/?page=3");
    act(() => result.current.s.sortBy(""));
    expect(result.current.loc.search).toBe("?page=3");
    act(() => result.current.s.sortBy("value"));
    expect(result.current.loc.search).toBe("?sort=value");
  });
});
