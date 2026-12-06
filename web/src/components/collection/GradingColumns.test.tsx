import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { BestNet, GradeCellView, GradingLines, fmtPop, popTip, signedMoney } from "./GradingColumns";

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

  it("fmtPop is compact and keeps null apart from 0", () => {
    expect([0, 5, 999, 1000, 1049, 5563, 9999, 14517, 1_200_000].map(fmtPop))
      .toEqual(["0", "5", "999", "1k", "1k", "5.6k", "10k", "15k", "1.2M"]);
    expect(fmtPop(null)).toBe("—");
    expect(fmtPop(undefined)).toBe("—");
  });
  const pop = { "8": 3020, "9": 8985, "10": 5563, total: 22156, as_of: "2026-12-01T00:00:00+00:00" };
  it("cell: third muted pop line with exact count, share and date in the tooltip", () => {
    render(<GradeCellView cell={cell()} pop={pop} grade="10" company="PSA" />);
    const line = screen.getByText("pop 5.6k");
    expect(line).toHaveClass("text-muted", "whitespace-nowrap");
    expect(line).toHaveAttribute("title", expect.stringContaining("5,563"));
    expect(line).toHaveAttribute("title", expect.stringContaining("25 % of 22,156"));
    expect(line).toHaveAttribute("title", expect.stringContaining("PriceCharting estimate, 2026-12-01"));
  });
  it("cell: official report has no ~, source + date + Pristine count in the tooltip; PriceCharting gets ~", () => {
    const official = { ...pop, source: "cgc", official: true, top: { pristine: 172 }, as_of: "2026-12-10T00:00:00+00:00" };
    const { rerender } = render(<GradeCellView cell={cell()} pop={official} grade="10" company="CGC" />);
    const line = screen.getByText("pop 5.6k");
    expect(line).toHaveAttribute("title", expect.stringContaining("CGC pop report, 2026-12-10"));
    expect(line).toHaveAttribute("title", expect.stringContaining("+172 Pristine 10"));
    rerender(<GradeCellView cell={cell()} pop={{ ...pop, source: "pricecharting", official: false }} grade="10" company="CGC" />);
    expect(screen.getByText("pop ~5.6k")).toHaveAttribute("title", expect.stringContaining("PriceCharting estimate"));
  });
  it("cell: pop follows the grade and company, BGS/CGC 10 says plain 10", () => {
    const { rerender } = render(<GradeCellView cell={cell()} pop={pop} grade="9" company="PSA" />);
    expect(screen.getByText("pop 9k")).toBeInTheDocument();
    rerender(<GradeCellView cell={cell()} pop={pop} grade="10" company="CGC" />);
    expect(screen.getByText("pop 5.6k")).toHaveAttribute("title", expect.stringContaining("Pristine"));
  });
  it("cell: unknown pop is a dash, zero is 0, a missing price still shows the pop", () => {
    const none = { "8": null, "9": null, "10": null, total: null, as_of: null };
    const { rerender } = render(<GradeCellView cell={cell()} pop={none} grade="8" company="BGS" />);
    expect(screen.getByText("pop —")).toHaveAttribute("title", expect.stringContaining("Fetch prices"));
    rerender(<GradeCellView cell={cell()} pop={{ ...pop, "10": 0 }} grade="10" company="PSA" />);
    expect(screen.getByText("pop 0")).toBeInTheDocument();
    rerender(<GradeCellView cell={null} pop={pop} grade="9" company="PSA" />);
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.getByText("pop 9k")).toBeInTheDocument();
  });
  it("cell without a pop block renders no pop line", () => {
    render(<GradeCellView cell={cell()} grade="8" company="PSA" />);
    expect(screen.queryByText(/^pop /)).toBeNull();
  });
  it("drawer lines show count and share per grade", () => {
    const g = (n: number) => cell({ value: n });
    render(<GradingLines u={{ company: "PSA", fee: 2500, raw_unit: 1000, grades: { "8": g(2000), "9": g(5000), "10": null },
      best_net: 1, worth: false, pop }} />);
    expect(screen.getByText("pop 5.6k · 25 %")).toBeInTheDocument();
    expect(screen.getByText("pop 3k · 14 %")).toBeInTheDocument();
    expect(popTip("PSA", "10", pop)).toContain("PSA 10: 5,563 graded");
  });
});
