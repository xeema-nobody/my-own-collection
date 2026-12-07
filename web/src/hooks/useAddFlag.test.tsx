import { describe, expect, it, vi } from "vitest";
import { renderHook } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import { useAddFlag } from "./useAddFlag";

const wrap = (url: string) => ({ children }: { children: ReactNode }) => <MemoryRouter initialEntries={[url]}>{children}</MemoryRouter>;

describe("useAddFlag", () => {
  it("opens once for its own flag and clears it, keeping other params", () => {
    const open = vi.fn();
    const { result } = renderHook(() => { useAddFlag("sealed", open); return useLocation(); }, { wrapper: wrap("/x?add=sealed&q=a") });
    expect(open).toHaveBeenCalledTimes(1);
    expect(result.current.search).toBe("?q=a");
  });
  it("ignores another flag and a disabled page", () => {
    const open = vi.fn();
    renderHook(() => useAddFlag("sealed", open), { wrapper: wrap("/x?add=other") });
    renderHook(() => useAddFlag("sealed", open, false), { wrapper: wrap("/x?add=sealed") });
    expect(open).not.toHaveBeenCalled();
  });
});
