import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { BulkBar } from "./BulkBar";

describe("BulkBar (20E)", () => {
  it("shows nothing without a selection", () => {
    const { container } = render(<BulkBar count={0} onClear={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });
  it("counts with the caller's wording, in the order count, actions, Clear selection, messages", async () => {
    const onClear = vi.fn();
    render(<BulkBar count={1} one="entry" many="entries" onClear={onClear} after={<span>after</span>}><button>Remove</button></BulkBar>);
    const bar = screen.getByRole("status");
    expect(bar).toHaveTextContent("1 entry selected");
    expect([...bar.children].map((c) => c.textContent)).toEqual(["1 entry selected", "Remove", "Clear selection", "after"]);
    await userEvent.click(screen.getByRole("button", { name: "Clear selection" }));
    expect(onClear).toHaveBeenCalled();
  });
  it("defaults to stacks", () => {
    render(<BulkBar count={2} onClear={() => {}} />);
    expect(screen.getByRole("status")).toHaveTextContent("2 stacks selected");
  });
});
