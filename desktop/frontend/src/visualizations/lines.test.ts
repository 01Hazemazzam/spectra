import { describe, expect, it } from "vitest";
import type { LinesView } from "../types/lab";
import { component, fullRange, heightOf, nearest, stems, traceNumbers } from "./lines";

const view = (x: number[], y: number[], change: Partial<LinesView> = {}): LinesView => ({
  type: "lines", shape: "line", points: x.length, x_range: [x[0] ?? 0, x[x.length - 1] ?? 1], x_name: "Time", x_unit: "s", y_name: "Amplitude", y_unit: "",
  series: [{ name: "a", x: Float64Array.from(x), y: Float32Array.from(y) }], ...change,
});

describe("line plots", () => {
  it("reads the nearest displayed point and stays silent in a gap", () => {
    const s = view([0, 1, 2], [5, 6, NaN]).series[0]!;
    expect(nearest(s, 0.4)).toEqual({ x: 0, y: 5 });
    expect(nearest(s, 0.6)).toEqual({ x: 1, y: 6 });
    expect(nearest(s, 9)).toBeNull();
  });

  it("scales to what is visible", () => {
    const v = view([0, 1, 2, 3], [0, 1, 0, 100]);
    expect(fullRange(v)).toEqual([0, 3]);
    expect(heightOf(v, [0, 2])[1]).toBeCloseTo(1.06);
    expect(heightOf(v, [0, 3])[1]).toBeCloseTo(106);
  });

  it("cuts rounding noise off a level plot", () => {
    const [low, high] = heightOf(view([0, 1], [-320, 0], { y_unit: "dB/Hz" }), [0, 1]);
    expect(low).toBeCloseTo(-106);
    expect(high).toBeCloseTo(6);
  });

  it("shows a constant and an empty plot with some height", () => {
    expect(heightOf(view([0, 1], [2, 2]), [0, 1])).toEqual([1.8, 2.2]);
    expect(heightOf(view([], []), [0, 1])).toEqual([0, 1]);
  });

  it("keeps the colour of a signal and picks one component", () => {
    expect(traceNumbers(["Sent", "Received"])).toEqual([1, 0]);
    expect(traceNumbers(["Received I", "Received Q"])).toEqual([0, 1]);
    expect(traceNumbers(["Input", "Other", "Output"])).toEqual([1, 2, 0]);
    expect(traceNumbers(["bpsk", "qpsk", "8psk"])).toEqual([0, 1, 2]);
    const both = view([0], [1]);
    both.series.push({ ...both.series[0]!, name: "Sent Q" });
    expect(component(both, "Q").series.map((s) => s.name)).toEqual(["Sent Q"]);
  });

  it("draws stems from zero with gaps between them", () => {
    const { x, y } = stems(view([1, 2], [3, -4]).series[0]!);
    expect([...x]).toEqual([1, 1, 1, 2, 2, 2]);
    expect([...y]).toEqual([0, 3, NaN, 0, -4, NaN]);
  });
});
