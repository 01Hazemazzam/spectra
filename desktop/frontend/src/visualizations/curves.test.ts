import { describe, expect, it } from "vitest";
import { type Curve, curveTable, extent } from "./curves";
import { around } from "./zoom";

const curve: Curve = { name: "A, \"b\"", points: [{ x: 0, y: 0.1, low: 0.05, high: 0.2, text: "" }, { x: 4, y: 0, low: 0, high: 1e-4, text: "" }], theory: [{ x: 0, y: 0.11 }, { x: 4, y: 1e-9 }] };

describe("measured curves", () => {
  it("shows points without errors at their upper limit and ignores theory far below", () => {
    const [low, high] = extent([curve], { name: "BER", log: true }, "y");
    expect(low).toBeGreaterThan(-4.5);
    expect(low).toBeLessThan(-4);
    expect(high).toBeGreaterThan(-1);
  });
  it("starts a linear scale at zero and survives an empty study", () => {
    expect(extent([curve], { name: "EVM" }, "y")[0]).toBe(0);
    expect(extent([], { name: "EVM" }, "y")).toEqual([0, 1]);
  });
  it("writes a table that a spreadsheet reads", async () => {
    const text = await curveTable([curve], { name: "Eb/N0", unit: "dB" }, { name: "BER" }).text();
    expect(text.split("\n").slice(0, 2)).toEqual(["case,Eb/N0 (dB),BER,95 % from,95 % to,theory", '"A, ""b""",0,0.1,0.05,0.2,0.11']);
  });
  it("zooms around the pointer", () => expect(around([0, 10], 0.25, 0.5)).toEqual([1.25, 6.25]));
});
