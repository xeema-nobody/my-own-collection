import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MoneyInput } from "./MoneyInput";

function Host(p: Partial<Parameters<typeof MoneyInput>[0]>) {
  const [v, setV] = useState("");
  return <MoneyInput aria-label="Price" value={v} onChange={setV} {...p} />;
}

describe("MoneyInput (20E)", () => {
  it("is a decimal text field named by aria-label and reports the typed text", async () => {
    const onChange = vi.fn();
    render(<MoneyInput aria-label="Price" value="" onChange={onChange} placeholder="12.00" />);
    const el = screen.getByRole("textbox", { name: "Price" });
    expect(el).toHaveAttribute("inputmode", "decimal");
    expect(el).toHaveAttribute("placeholder", "12.00");
    await userEvent.type(el, "5");
    expect(onChange).toHaveBeenCalledWith("5");
  });
  it("label wraps it in a Field; the aria-label still wins as the name", () => {
    render(<Host label="Price per unit (€)" />);
    expect(screen.getByText("Price per unit (€)")).toBeInTheDocument();
    expect(screen.getByLabelText("Price")).toBeInTheDocument();
  });
  it("numeric keeps the browser number input (step 0.01, min 0)", () => {
    render(<Host numeric />);
    const el = screen.getByLabelText("Price");
    expect(el).toHaveAttribute("type", "number"); expect(el).toHaveAttribute("step", "0.01"); expect(el).toHaveAttribute("min", "0");
  });
  it("flags text that is not an amount with aria-invalid, accepts comma and dot", async () => {
    render(<Host />);
    const el = screen.getByLabelText("Price");
    await userEvent.type(el, "abc");
    expect(el).toHaveAttribute("aria-invalid", "true");
    await userEvent.clear(el);
    await userEvent.type(el, "12,5");
    expect(el).not.toHaveAttribute("aria-invalid");
  });
  it("shows hint and error, and Clear only while there is text", async () => {
    const onClear = vi.fn();
    const { rerender } = render(<MoneyInput aria-label="Price" value="" onChange={() => {}} hint="Leave empty when free" error="Too high" onClear={onClear} />);
    expect(screen.getByText("Leave empty when free")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Too high");
    expect(screen.queryByRole("button", { name: "Clear" })).toBeNull();
    rerender(<MoneyInput aria-label="Price" value="3" onChange={() => {}} onClear={onClear} />);
    await userEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(onClear).toHaveBeenCalled();
  });
});
