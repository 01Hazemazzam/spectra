// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as engine from "../services/engine";
import { cursorLevel, heatRange, inBand, levelAt, offsetDb, samplesPerSymbol, strongestNear, toScene, type Trace, useAnalyzer } from "./analyzer";

const trace = {
  x: Float64Array.of(0, 10, 20, 30), levelDb: Float32Array.of(-80, -80, -30, -80), enbw_hz: 1000, low: 0, high: 30, bin_width: 1, peaks: [],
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

it("puts a cursor on the peak itself when one is within reach", () => {
  const peaks = [{ frequency: 20.4, level_db: -29.5, snr_db: 40 }];
  const t = { ...trace, peaks };
  expect(strongestNear(t, 13, 8)).toBe(20.4);
  expect(cursorLevel(t, 20.4)).toBe(-29.5);
  expect(cursorLevel(t, 10)).toBeCloseTo(-80);
});

it("fits the waterfall colours to the noise and the strongest signal", () => {
  const w = { rows: [Float32Array.of(-81, -33.2)] } as never;
  expect(heatRange(w, -80)).toEqual([-85, -30]);
  expect(heatRange(w, null)).toEqual([-90, -30]);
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
  expect(samplesPerSymbol(2e6, 250e3, "qpsk")).toBe(8);
  expect(samplesPerSymbol(1e6, 5e5, "4fsk")).toBe(5);
});

it("leaves out signals the band cannot carry, without changing them", () => {
  const { signals } = useAnalyzer.getState();
  const qpsk = signals[0]!;
  expect([inBand(qpsk, 2e6, true), inBand(qpsk, 2e6, false), inBand(qpsk, 9e5, true)]).toEqual([true, false, false]);
  expect(toScene(2e6, false, [qpsk]).carriers).toEqual([]);
});

describe("sweeping", () => {
  const pack = (values: number[], dtype: "f4" | "f8", shape: number[]) => {
    const bytes = new Uint8Array((dtype === "f8" ? Float64Array : Float32Array).from(values).buffer);
    return { dtype, shape, data: btoa(String.fromCharCode(...bytes)) };
  };
  /** Every waterfall row carries the number of its sweep. */
  const answer = async (request: { sweep: number }) => ({
    sweep: request.sweep, compute_ms: 1,
    traces: [{
      freqs: pack([0, 1], "f8", [2]), level_db: pack([-10, -20], "f4", [2]), low: 0, high: 1, enbw_hz: 1, record_seconds: 1, peaks: [], bin_width: 1,
      waterfall: pack([request.sweep, request.sweep], "f4", [2, 1]),
    }],
  });
  const settle = (ms: number) => vi.advanceTimersByTimeAsync(ms);
  const rows = () => useAnalyzer.getState().waterfall!.rows.map((r) => r[0]);

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(engine, "sweep").mockImplementation(answer as never);
    useAnalyzer.setState({ running: false, sweepIndex: 0, waterfall: null, error: null });
  });
  afterEach(async () => {
    useAnalyzer.getState().stop();
    await settle(1000);
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("goes on after the page was closed, but not when the user stopped it", () => {
    const wanted = () => useAnalyzer.getState().wanted;
    useAnalyzer.getState().run();
    useAnalyzer.getState().pause();
    expect(useAnalyzer.getState().running).toBe(false);
    expect(wanted()).toBe(true);
    useAnalyzer.getState().stop();
    expect(wanted()).toBe(false);
  });

  it("keeps one chain and one copy of every sweep when settings change while running", async () => {
    useAnalyzer.getState().run();
    await settle(10);
    for (let i = 0; i < 5; i++) {
      useAnalyzer.getState().configure({ peak_threshold_db: 10 + i });
      await settle(10);
    }
    expect(rows()).toEqual([1, 1]);
    const before = useAnalyzer.getState().sweepIndex;
    await settle(900);
    const passed = useAnalyzer.getState().sweepIndex - before;
    expect(passed).toBeGreaterThanOrEqual(8);
    expect(passed).toBeLessThanOrEqual(10);
    const newest = useAnalyzer.getState().sweepIndex;
    expect(rows()).toEqual(Array.from({ length: newest }, (_, i) => [newest - i, newest - i]).flat());
  });

  it("halts on a refused setting and continues once it is corrected", async () => {
    useAnalyzer.getState().run();
    await settle(10);
    vi.mocked(engine.sweep).mockRejectedValueOnce(new engine.EngineError("Too narrow."));
    useAnalyzer.getState().configure({ fft_size: 1 });
    await settle(500);
    expect(useAnalyzer.getState()).toMatchObject({ error: "Too narrow.", sweepIndex: 1 });
    useAnalyzer.getState().configure({ fft_size: 2048 });
    await settle(500);
    expect(useAnalyzer.getState().error).toBeNull();
    expect(useAnalyzer.getState().sweepIndex).toBeGreaterThan(3);
  });
});
