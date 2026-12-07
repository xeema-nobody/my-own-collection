import { describe, expect, it, vi } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useBundleDialog } from "./useBundlePreview";

const T = { timeout: 4000 };   // jsdom under a loaded VM
const preview = (over: object = {}) => ({ kind: "purchase", ok: true, total: 1000, reference_total: 2500, items: [{ id: "s1" }], ...over });
const wrap = (children: ReactNode) => children;
const setup = (props: Partial<Parameters<typeof useBundleDialog<{ total: number }>>[0]> = {}) => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const fns = { preview: vi.fn(async () => preview() as any), submit: vi.fn(async () => ({ id: "B" }) as any), onClose: vi.fn(), onDone: vi.fn() };
  const Wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={qc}>{wrap(children)}</QueryClientProvider>;
  const hook = renderHook((p: { body: { total: number } | null }) => useBundleDialog<{ total: number }>({ name: "t-preview", open: true, rowCount: 1, ...fns, ...props, body: p.body }),
    { wrapper: Wrapper, initialProps: { body: { total: 1000 } as { total: number } | null } });
  return { ...hook, ...fns };
};

describe("useBundleDialog (20D)", () => {
  it("previews the body, indexes the items by id and is ready when the preview is ok", async () => {
    const h = setup();
    await waitFor(() => expect(h.result.current.p?.total).toBe(1000), T);
    expect(h.result.current.byId.get("s1")).toBeTruthy();
    await waitFor(() => expect(h.result.current.can).toBe(true), T);
    expect(h.preview).toHaveBeenCalledWith({ total: 1000 });
  });
  it("a null body never fires and cannot confirm", async () => {
    const h = setup();
    h.rerender({ body: null });
    await new Promise((r) => setTimeout(r, 20));
    expect(h.result.current.p).toBeUndefined();
    expect(h.result.current.can).toBe(false);
    expect(h.preview).toHaveBeenCalledTimes(1);   // only the first body
  });
  it("no rows or a closed dialog never fire", async () => {
    const a = setup({ rowCount: 0 });
    const b = setup({ open: false });
    await new Promise((r) => setTimeout(r, 20));
    expect(a.preview).not.toHaveBeenCalled();
    expect(b.preview).not.toHaveBeenCalled();
  });
  it("is stale after an edit until the new preview arrived", async () => {
    const h = setup();
    await waitFor(() => expect(h.result.current.can).toBe(true), T);
    let release: (v: unknown) => void = () => {};
    h.preview.mockImplementationOnce(() => new Promise((r) => { release = r as (v: unknown) => void; }) as any);
    h.rerender({ body: { total: 2000 } });
    await waitFor(() => expect(h.result.current.stale).toBe(true), T);
    expect(h.result.current.can).toBe(false);
    await waitFor(() => expect(h.preview).toHaveBeenCalledTimes(2), T);   // the request is in flight (`release` is its resolver)
    await act(async () => { release(preview({ total: 2000 })); });
    await waitFor(() => expect(h.result.current.can).toBe(true), T);
  });
  it("a preview that is not ok cannot confirm; `also` false blocks too", async () => {
    const h = setup({ preview: vi.fn(async () => preview({ ok: false }) as any) });
    await waitFor(() => expect(h.result.current.p).toBeTruthy(), T);
    expect(h.result.current.can).toBe(false);
    const g = setup({ also: false });
    await waitFor(() => expect(g.result.current.p).toBeTruthy(), T);
    expect(g.result.current.can).toBe(false);
  });
  it("fills the default total from the reference until the user typed one", async () => {
    const set = vi.fn();
    setup({ defaultTotal: { typed: false, set } });
    await waitFor(() => expect(set).toHaveBeenCalledWith("25.00"), T);
    const typed = vi.fn();
    setup({ defaultTotal: { typed: true, set: typed } });
    await new Promise((r) => setTimeout(r, 20));
    expect(typed).not.toHaveBeenCalled();
  });
  it("confirm keeps the record; close calls onDone only after a save", async () => {
    const h = setup();
    await waitFor(() => expect(h.result.current.can).toBe(true), T);
    act(() => h.result.current.close());
    expect(h.onClose).toHaveBeenCalledTimes(1); expect(h.onDone).not.toHaveBeenCalled();
    await act(async () => { h.result.current.confirm.mutate(); });
    await waitFor(() => expect(h.result.current.result).toEqual({ id: "B" }), T);
    expect(h.submit).toHaveBeenCalledWith({ total: 1000 });
    act(() => h.result.current.close());
    expect(h.onDone).toHaveBeenCalledTimes(1);
  });
});
