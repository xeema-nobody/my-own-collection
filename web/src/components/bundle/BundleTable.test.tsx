import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Adjustment, BundleFooter, BundleTable, SOURCE_LABEL, WeightInput } from "./BundleTable";
import { BundleResult } from "./BundleResult";

describe("bundle pieces (20D)", () => {
  it("WeightInput shows the source badge and the placeholder only for a missing price", async () => {
    const onChange = vi.fn();
    const { rerender } = render(<WeightInput label="Weight of A" width="w-20" value="" placeholder="type a price" source="missing" onChange={onChange} />);
    expect(screen.getByLabelText("Weight of A")).toHaveAttribute("placeholder", "type a price");
    expect(screen.getByText(SOURCE_LABEL.missing)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Weight of A"), "5");
    expect(onChange).toHaveBeenCalledWith("5");
    rerender(<WeightInput label="Weight of A" width="w-20" value="2.50" placeholder="type a price" source="manual" onChange={onChange} />);
    expect(screen.getByLabelText("Weight of A")).toHaveAttribute("placeholder", "");
    expect(screen.getByText("Typed")).toBeInTheDocument();
  });
  it("Adjustment words and rounding follow the sign; nothing without an adjustment", () => {
    const { container, rerender } = render(<Adjustment p={{ adjustment: 150, adjustment_pct: 10.5 } as any} plus="discount" minus="premium" />);
    expect(container.textContent).toMatch(/discount .*1[.,]50.* \(10\.5 %\)/);
    rerender(<Adjustment p={{ adjustment: -50, adjustment_pct: null } as any} plus="saving" minus="premium" />);
    expect(container.textContent).toMatch(/premium .*0[.,]50/);
    rerender(<Adjustment p={{ adjustment: null } as any} plus="a" minus="b" />);
    expect(container.textContent).toBe("");
  });
  it("BundleTable renders its heads and rows", () => {
    render(<BundleTable heads={[{ label: "Item" }, { label: "Price", num: true }]}><tr><td>row</td></tr></BundleTable>);
    expect(screen.getByRole("columnheader", { name: "Price" })).toBeInTheDocument();
    expect(screen.getByText("row")).toBeInTheDocument();
  });
  it("BundleFooter: confirm label, pending label, error, Close after saving", async () => {
    const onConfirm = vi.fn(); const onClose = vi.fn();
    const props = { can: true, pending: false, label: "Sell", pendingLabel: "Selling…", error: null, onConfirm, onClose };
    const { rerender } = render(<BundleFooter {...props} done={false} />);
    await userEvent.click(screen.getByRole("button", { name: "Sell" }));
    expect(onConfirm).toHaveBeenCalled();
    rerender(<BundleFooter {...props} done={false} can={false} pending error={new Error("boom")} />);
    expect(screen.getByRole("button", { name: "Selling…" })).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("boom");
    rerender(<BundleFooter {...props} done />);
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: "Cancel" })).toBeNull();
  });
  it("BundleResult is a status region with the message and the members", () => {
    render(<BundleResult message="Done." members={<li>A: 1</li>} />);
    expect(screen.getByRole("status")).toHaveTextContent("Done.");
    expect(screen.getByText("A: 1")).toBeInTheDocument();
  });
});
