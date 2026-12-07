import { describe, expect, it, afterEach } from "vitest";
import { act, renderHook } from "@testing-library/react";
import { useDebounced } from "./useDebounced";

const g = globalThis as { __MOC_DEBOUNCE_MS__?: number };
afterEach(() => { g.__MOC_DEBOUNCE_MS__ = 0; });

describe("useDebounced", () => {
  it("waits the given delay when no test override is set (production behaviour)", async () => {
    delete g.__MOC_DEBOUNCE_MS__;
    const { result, rerender } = renderHook(({ v }) => useDebounced(v, 80), { initialProps: { v: "a" } });
    rerender({ v: "b" });
    expect(result.current).toBe("a");
    await act(() => new Promise((r) => setTimeout(r, 140)));
    expect(result.current).toBe("b");
  });
  it("the test override removes the wait", async () => {
    const { result, rerender } = renderHook(({ v }) => useDebounced(v, 5000), { initialProps: { v: "a" } });
    rerender({ v: "b" });
    await act(() => new Promise((r) => setTimeout(r, 10)));
    expect(result.current).toBe("b");
  });
});
