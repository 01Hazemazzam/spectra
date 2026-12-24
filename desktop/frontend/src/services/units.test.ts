import { describe, expect, it } from "vitest";
import { axisTicks, decibel, parseSi, quantity, si, ticks } from "./units";

describe("si", () => {
  it("uses engineering prefixes", () => {
    expect(si(250_000, "Hz")).toBe("250\u202fkHz");
    expect(si(-1_234_567, "Hz")).toBe("−1.235\u202fMHz");
    expect(si(0.0087, "s")).toBe("8.7\u202fms");
    expect(si(0, "Hz")).toBe("0\u202fHz");
    expect(si(999.99999999999, "Hz")).toBe("1\u202fkHz");
  });
  it("shows as many digits as the resolution deserves", () => {
    expect(si(380_123.4, "Hz", 100)).toBe("380.1\u202fkHz");
    expect(si(380_000, "Hz", 1)).toBe("380.000\u202fkHz");
  });
});

describe("parseSi", () => {
  it.each([
    ["200k", 200_000],
    ["1.5 MHz", 1.5e6],
    ["−3e3", -3000],
    ["12", 12],
    [".5M", 5e5],
    ["1,5 kHz", 1500],
    ["2 m", 0.002],
  ])("reads %s", (text, value) => expect(parseSi(text, "Hz")).toBeCloseTo(value, 9));
  it.each(["", "abc", "1..2", "3 Hzz", "k"])("rejects %j", (t) => expect(parseSi(t, "Hz")).toBeNull());
  it("round-trips what si prints", () => {
    for (const v of [1, -450e3, 1.25e6, 0.04]) expect(parseSi(si(v, "Hz"), "Hz")).toBeCloseTo(v, 9);
  });
});

it("places round ticks", () => {
  expect(ticks(-1e6, 1e6)).toEqual([-1e6, -8e5, -6e5, -4e5, -2e5, 0, 2e5, 4e5, 6e5, 8e5, 1e6]);
  expect(ticks(376_000, 388_000)).toEqual([376e3, 377e3, 378e3, 379e3, 380e3, 381e3, 382e3, 383e3, 384e3, 385e3, 386e3, 387e3, 388e3]);
  expect(ticks(5, 5)).toEqual([]);
  expect(axisTicks(-1e6, 1e6, "Hz", 4)).toEqual({
    values: [-1e6, -5e5, 0, 5e5, 1e6], labels: ["−1", "−0.5", "0", "0.5", "1"], unit: "MHz",
  });
});

it("gives prefixes only to units that take them", () => {
  expect(axisTicks(0, 2000, "samples", 4)).toMatchObject({ labels: ["0", "500", "1000", "1500", "2000"], unit: "samples" });
  expect(quantity(-0.25, "")).toBe("−0.2500");
  expect(quantity(1500, "samples", 1)).toBe("1500\u202fsamples");
  expect(quantity(-12.345, "dB/Hz")).toBe("−12.35\u202fdB/Hz");
  expect(quantity(0.0015, "s")).toBe("1.5\u202fms");
  expect(quantity(0.0000123, "")).toBe("1.23e−5");
});

it("prints a real minus sign", () => expect(decibel(-12.34)).toBe("−12.3"));
