import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ActionError, InlineAction } from "./InlineAction";

describe("InlineAction (20E)", () => {
  it("is a named form with a heading; submit calls onSubmit and prevents the page reload", async () => {
    const onSubmit = vi.fn();
    render(<InlineAction label="Move to Own" title="Move X to Own" onSubmit={onSubmit}><button type="submit">Go</button></InlineAction>);
    expect(screen.getByRole("form", { name: "Move to Own" })).toBeInTheDocument();
    expect(screen.getByText("Move X to Own")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Go" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });
  it("compact and roomy variants differ in spacing and heading weight", () => {
    const { rerender } = render(<InlineAction label="A" title="T" onSubmit={() => {}} compact>x</InlineAction>);
    expect(screen.getByRole("form")).toHaveClass("space-y-2", "text-sm");
    rerender(<InlineAction label="A" title="T" onSubmit={() => {}}>x</InlineAction>);
    expect(screen.getByRole("form")).toHaveClass("space-y-3");
    expect(screen.getByRole("form")).not.toHaveClass("text-sm");
  });
  it("ActionError shows text or an Error message and nothing without an error", () => {
    const { rerender, container } = render(<ActionError error={new Error("boom")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("boom");
    rerender(<ActionError error="plain" compact />);
    expect(screen.getByRole("alert")).toHaveTextContent("plain");
    rerender(<ActionError error={null} />);
    expect(container).toBeEmptyDOMElement();
  });
});
