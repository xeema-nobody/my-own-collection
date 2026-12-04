import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { BestNet, GradeCellView, signedMoney } from "./GradingColumns";

const cell = (over: object = {}) => ({ value: 9000, net: 5500, estimated: false, thin: false, sample_size: 3, price_kind: "sold",
  source: "altxyz", grade_key_used: "PSA9", match: "exact", ...over });

describe("GradingColumns", () => {
  it("signs money and never turns a missing value into 0", () => {
    expect(signedMoney(1230)).toBe("+€12.30");
    expect(signedMoney(-800)).toBe("-€8.00");
    expect(signedMoney(0)).toBe("€0.00");
    expect(signedMoney(null)).toBe("—");
  });
  it("cell: price, net, tooltip with kind / source / sales; ≈ and thin flags", () => {
    render(<GradeCellView cell={cell({ estimated: true, thin: true })} />);
    expect(screen.getByText("≈")).toBeInTheDocument();
    expect(screen.getByText("thin")).toBeInTheDocument();
    expect(screen.getByText("€90.00").closest("div")).toHaveAttribute("title", expect.stringContaining("altxyz"));
    expect(screen.getByText("+€55.00")).toHaveClass("text-accent");
  });
  it("cell without data is a dash, negative net is muted", () => {
    const { rerender } = render(<GradeCellView cell={null} />);
    expect(screen.getByText("—")).toBeInTheDocument();
    rerender(<GradeCellView cell={cell({ net: -800 })} />);
    expect(screen.getByText("-€8.00")).toHaveClass("text-muted");
  });
  it("best net dash when none", () => {
    render(<BestNet u={null} />);
    expect(screen.getByText("—")).toBeInTheDocument();
  });
});
