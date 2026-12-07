import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useSelection } from "./useSelection";

describe("useSelection", () => {
  it("toggles, selects all visible, clears", () => {
    const { result } = renderHook(() => useSelection<string>());
    act(() => result.current.toggle("a"));
    expect(result.current.has("a")).toBe(true);
    act(() => result.current.toggle("a"));
    expect(result.current.size).toBe(0);
    act(() => result.current.toggleAll(["a", "b"]));
    expect(result.current.ids).toEqual(["a", "b"]);
    act(() => result.current.toggleAll(["a", "b"]));
    expect(result.current.size).toBe(0);
    act(() => result.current.toggleAll(["a", "b"]));
    act(() => result.current.clear());
    expect(result.current.size).toBe(0);
  });
  it("select-all keeps ids selected on other pages", () => {
    const { result } = renderHook(() => useSelection<string>(["z"]));
    act(() => result.current.toggleAll(["a"]));
    expect(result.current.ids.sort()).toEqual(["a", "z"]);
    act(() => result.current.toggleAll(["a"]));
    expect(result.current.ids).toEqual(["z"]);
  });
});
