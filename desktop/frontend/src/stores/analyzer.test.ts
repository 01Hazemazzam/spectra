// @vitest-environment jsdom
import { beforeEach, expect, it } from "vitest";
import { levelAt, offsetDb, samplesPerSymbol, strongestNear, toScene, type Trace, useAnalyzer } from "./analyzer";

const trace = {
  x: Float64Array.of(0, 10, 20, 30), levelDb: Float32Array.of(-80, -80, -30, -80), enbw_hz: 1000, low: 0, high: 30,
} as unknown as Trace;

beforeEach(() => useAnalyzer.setState({ live: trace, quantity: "level", refDb: 0, dbPerDiv: 10 }));

it("reads levels between points and refuses to guess outside", () => {
  expect(levelAt(trace, 15)).toBeCloseTo(-55);
  expect(levelAt(trace, 30)).toBeCloseTo(-80);
  expect(levelAt(trace, 31)).toBeNull();
});

it("snaps a click to the strongest point within reach only", () => {
  expect(strongestNear(trace, 13, 8)).toBe(20);
  expect(strongestNear(trace, 13, 2)).toBe(13);
});

it("keeps the picture in place when switching between power and density", () => {
  expect(offsetDb("density", 1000)).toBeCloseTo(-30);
  useAnalyzer.getState().display({ quantity: "density" });
  expect(useAnalyzer.getState().refDb).toBe(-30);
  useAnalyzer.getState().display({ quantity: "level" });
  expect(useAnalyzer.getState().refDb).toBe(0);
});

it("builds a scene with the stated powers, for I/Q and real samples", () => {
  const { signals } = useAnalyzer.getState();
  const tone = { ...signals.find((s) => s.type === "tone")!, levelDb: -20 };
  expect(toScene(2e6, true, [tone]).components[0]!.amplitude).toBeCloseTo(0.1);
  expect(toScene(2e6, false, [tone]).components[0]!.amplitude! ** 2 / 2).toBeCloseTo(0.01);
  expect(toScene(2e6, true, [{ ...tone, on: false }]).components).toEqual([]);
  expect(samplesPerSymbol(2e6, 250e3)).toBe(8);
});
