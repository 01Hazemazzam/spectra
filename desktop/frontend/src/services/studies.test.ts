import { describe, expect, it } from "vitest";
import { merge } from "./merge";
import { autoLabel, DEFAULTS, freeLabel, grid, gridOf } from "./studies";

describe("study settings", () => {
  it("builds the points of a sweep without rounding dirt and within the limit", () => {
    expect(grid(0, 0.3, 0.1)).toEqual([0, 0.1, 0.2, 0.3]);
    expect(grid(0, 1000, 1)).toHaveLength(100);
    expect(grid(5, 5, 1)).toEqual([5]);
    expect(gridOf(grid(-2, 8, 2))).toEqual({ first: -2, last: 8, step: 2 });
  });
  it("names cases and avoids doubles", () => {
    expect(autoLabel("ber", { ...DEFAULTS.ber, scheme: "2fsk", fsk_coherent: true })).toBe("2-FSK, coherent");
    expect(autoLabel("link", DEFAULTS.link)).toBe("QPSK, MMSE");
    expect(freeLabel("QPSK", ["QPSK", "QPSK (2)"])).toBe("QPSK (3)");
  });
  it("replaces lists and combines objects", () => expect(merge({ a: { b: 1, c: [1, 2] } }, { a: { c: [3] } })).toEqual({ a: { b: 1, c: [3] } }));
});
