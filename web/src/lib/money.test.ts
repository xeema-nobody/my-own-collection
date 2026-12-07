import { describe, expect, it } from "vitest";
import { centsToInput, parseEuros } from "./money";

describe("parseEuros", () => {
  it("parses dot and comma", () => {
    expect(parseEuros("12.5")).toBe(1250);
    expect(parseEuros("12,5")).toBe(1250);
    expect(parseEuros(" 3 ")).toBe(300);
  });
  it("empty, blank and garbage are null, never 0", () => {
    expect(parseEuros("")).toBeNull();
    expect(parseEuros("   ")).toBeNull();
    expect(parseEuros("abc")).toBeNull();
    expect(parseEuros("1,2,3")).toBeNull();
    expect(parseEuros("Infinity")).toBeNull();
  });
  it("negative is null, zero is allowed unless positive is required", () => {
    expect(parseEuros("-1")).toBeNull();
    expect(parseEuros("0")).toBe(0);
    expect(parseEuros("0", { positive: true })).toBeNull();
    expect(parseEuros("0.01", { positive: true })).toBe(1);
  });
  it("rounds to integer cents", () => {
    expect(parseEuros("1.005")).toBe(101);
    expect(parseEuros("19.99")).toBe(1999);
    expect(parseEuros("0.1")).toBe(10);
  });
  it("handles large values", () => {
    expect(parseEuros("1000000")).toBe(100000000);
  });
});

describe("centsToInput", () => {
  it("formats two decimals, empty for missing", () => {
    expect(centsToInput(1250)).toBe("12.50");
    expect(centsToInput(0)).toBe("0.00");
    expect(centsToInput(null)).toBe("");
    expect(centsToInput(undefined)).toBe("");
  });
});
