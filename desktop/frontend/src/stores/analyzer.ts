import { create } from "zustand";
import { saveFile } from "../services/desktop";
import { EngineOffline, sweep, sweepCsv, unpack } from "../services/engine";
import type { AnalyzerSettings, Scene, TraceResponse } from "../types/engine";
import { useApp } from "./app";

export type Signal = {
  id: number;
  on: boolean;
  type: "carrier" | "tone" | "chirp" | "noise";
  frequency: number;
  frequencyEnd: number;
  levelDb: number;
  scheme: string;
  symbolRate: number;
  rolloff: number;
  burst: boolean;
  burstPeriod: number;
  burstDuty: number;
};

export type Trace = Omit<TraceResponse, "freqs" | "level_db" | "waterfall"> & {
  x: Float64Array;
  levelDb: Float32Array;
};

export type Waterfall = {
  /** Newest row first. */
  rows: Float32Array[];
  low: number;
  high: number;
  enbwHz: number;
  rowSeconds: number;
  /** Sweep the newest rows belong to. */
  sweep: number;
};

export type Quantity = "level" | "density";
export type Cursor = "a" | "b";

type Analyzer = {
  fs: number;
  iq: boolean;
  signals: Signal[];
  settings: AnalyzerSettings;
  quantity: Quantity;
  linear: boolean;
  refDb: number;
  dbPerDiv: number;
  /** Waterfall colour range as power in dB; null follows the signal. */
  heat: [number, number] | null;
  show: { peaks: boolean; noise: boolean; occupied: boolean };
  running: boolean;
  sweepIndex: number;
  live: Trace | null;
  held: Trace[];
  waterfall: Waterfall | null;
  cursors: Record<Cursor, number | null>;
  computeMs: number;
  error: string | null;

  configure: (change: Partial<AnalyzerSettings>) => void;
  setBand: (fs: number, iq: boolean) => void;
  setRange: (low: number, high: number) => void;
  fullSpan: () => void;
  display: (change: Partial<Pick<Analyzer, "quantity" | "linear" | "refDb" | "dbPerDiv" | "heat" | "show">>) => void;
  addSignal: (type: Signal["type"]) => number;
  editSignal: (id: number, change: Partial<Signal>) => void;
  removeSignal: (id: number) => void;
  /** The user wants live sweeps. Stays true while the page is closed or the engine is away. */
  wanted: boolean;
  run: () => void;
  stop: () => void;
  /** Until the page is open again. */
  pause: () => void;
  single: () => void;
  hold: () => void;
  releaseHeld: () => void;
  setCursor: (which: Cursor, frequency: number | null) => void;
  /** Every bin of this sweep as CSV, or a picture of the spectrum made by the page. */
  save: (picture?: () => Promise<Blob>) => Promise<void>;
};

export const WATERFALL_ROWS = 160;
const MIN_SWEEP_MS = 90;

const signal = (id: number, change: Partial<Signal>): Signal => ({
  id, on: true, type: "tone", frequency: 0, frequencyEnd: 200e3, levelDb: -20, scheme: "qpsk",
  symbolRate: 100e3, rolloff: 0.25, burst: false, burstPeriod: 0.04, burstDuty: 0.35, ...change,
});

/** A band with something to find: a weak tone 3 kHz from a strong one, and a transmitter in bursts. */
const DEMO: Signal[] = [
  signal(1, { type: "carrier", scheme: "qpsk", frequency: -450e3, symbolRate: 250e3, levelDb: -12 }),
  signal(2, { type: "carrier", scheme: "16qam", frequency: 100e3, symbolRate: 125e3, levelDb: -22 }),
  signal(3, { type: "tone", frequency: 380e3, levelDb: -30 }),
  signal(4, { type: "tone", frequency: 383e3, levelDb: -52 }),
  signal(5, { type: "carrier", scheme: "2fsk", frequency: 700e3, symbolRate: 50e3, levelDb: -26, burst: true }),
  signal(6, { type: "noise", levelDb: -50 }),
];

/** The engine needs a whole number of samples per symbol, and FSK tones must fit in the band. */
export const samplesPerSymbol = (fs: number, rate: number, scheme: string): number =>
  Math.min(4096, Math.max(minSamplesPerSymbol(scheme), Math.round(fs / rate)));
export const minSamplesPerSymbol = (scheme: string): number => (scheme === "4fsk" ? 5 : scheme === "2fsk" ? 3 : 2);

/** False when the sampling rate or real samples leave no room for this signal. It is then not sent. */
export function inBand(s: Signal, fs: number, iq: boolean): boolean {
  if (s.type === "noise") return true;
  const tops = s.type === "chirp" ? [s.frequency, s.frequencyEnd] : [s.frequency];
  return tops.every((f) => Math.abs(f) < fs / 2 && (iq || f >= 0));
}

export function toScene(fs: number, iq: boolean, signals: Signal[]): Scene {
  const amplitude = (db: number) => 10 ** (db / 20) * (iq ? 1 : Math.SQRT2);
  const on = signals.filter((s) => s.on && inBand(s, fs, iq));
  return {
    fs, iq, seed: 1,
    components: on.flatMap((s): Scene["components"] => {
      if (s.type === "noise") return [{ kind: "noise", power: 10 ** (s.levelDb / 10) }];
      if (s.type === "tone") return [{ kind: "cosine", frequency: s.frequency, amplitude: amplitude(s.levelDb) }];
      if (s.type === "chirp")
        return [{ kind: "chirp", frequency: s.frequency, frequency_end: s.frequencyEnd, amplitude: amplitude(s.levelDb) }];
      return [];
    }),
    carriers: on
      .filter((s) => s.type === "carrier")
      .map((s) => ({
        scheme: s.scheme, frequency: s.frequency, power_db: s.levelDb, sps: samplesPerSymbol(fs, s.symbolRate, s.scheme),
        rolloff: s.rolloff, burst_period: s.burst ? s.burstPeriod : null, burst_duty: s.burstDuty,
      })),
  };
}

export const useAnalyzer = create<Analyzer>((set, get) => {
  let busy = false;
  let again = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const request = () => {
    const s = get();
    return { scenes: [toScene(s.fs, s.iq, s.signals)], settings: s.settings, sweep: s.sweepIndex };
  };

  /** Only one request is on its way at a time; changes made meanwhile are measured right after. */
  async function measure(): Promise<void> {
    if (busy) {
      again = true;
      return;
    }
    busy = true;
    clearTimeout(timer); // an edit replaces the sweep that was waiting
    let failed = false;
    const began = performance.now();
    try {
      const response = await sweep(request());
      const { freqs, level_db, waterfall, ...rest } = response.traces[0]!;
      const live: Trace = { ...rest, x: unpack(freqs) as Float64Array, levelDb: unpack(level_db) as Float32Array };
      set({ live, waterfall: scroll(get().waterfall, live, waterfall, response.sweep), computeMs: response.compute_ms, error: null });
    } catch (e) {
      // A refused request keeps `running`: correcting the setting measures again and continues.
      failed = true;
      if (e instanceof EngineOffline) useApp.getState().engineLost();
      set({ error: (e as Error).message, ...(e instanceof EngineOffline && { running: false }) });
    } finally {
      busy = false;
    }
    if (again) {
      again = false;
      void measure();
    } else if (get().running && !failed) {
      timer = setTimeout(() => {
        if (!get().running) return;
        set({ sweepIndex: get().sweepIndex + 1 });
        void measure();
      }, Math.max(0, MIN_SWEEP_MS - (performance.now() - began)));
    }
  }

  function scroll(old: Waterfall | null, live: Trace, packed: TraceResponse["waterfall"], sweep: number): Waterfall | null {
    if (!packed) return old;
    const [count, columns] = packed.shape as [number, number];
    const data = unpack(packed) as Float32Array;
    const fresh = Array.from({ length: count }, (_, i) => data.subarray((count - 1 - i) * columns, (count - i) * columns));
    const rowSeconds = live.record_seconds / count;
    const same =
      old !== null && old.low === live.low && old.high === live.high && old.enbwHz === live.enbw_hz &&
      old.rowSeconds === rowSeconds && old.rows[0]?.length === columns;
    // The same sweep measured again, after an edit, replaces its rows. Time must not run twice.
    const past = !same ? [] : old.sweep === sweep ? old.rows.slice(count) : sweep === old.sweep + 1 ? old.rows : [];
    const rows = [...fresh, ...past].slice(0, WATERFALL_ROWS);
    return { rows, low: live.low, high: live.high, enbwHz: live.enbw_hz, rowSeconds, sweep };
  }

  const change = (patch: Partial<Analyzer>) => {
    set(patch);
    void measure();
  };

  return {
    fs: 2e6, iq: true, signals: DEMO,
    settings: {
      fft_size: 2048, window: "blackman", beta: 8.6, overlap: 0.5, averages: 16, detector: "mean",
      center: null, span: null, peak_threshold_db: 15, peak_excursion_db: 6, max_peaks: 6, occupied_fraction: 0.99, waterfall_rows: 4,
    },
    quantity: "level", linear: false, refDb: 0, dbPerDiv: 10, heat: null,
    show: { peaks: true, noise: true, occupied: false },
    running: false, wanted: true, sweepIndex: 0, live: null, held: [], waterfall: null, cursors: { a: null, b: null },
    computeMs: 0, error: null,

    configure: (patch) => change({ settings: { ...get().settings, ...patch } }),
    setBand: (fs, iq) => change({ fs, iq, held: [], settings: { ...get().settings, center: null, span: null } }),
    setRange: (low, high) => {
      const { fs, iq } = get();
      const [bottom, top] = iq ? [-fs / 2, fs / 2] : [0, fs / 2];
      const span = Math.min(Math.max(high - low, (top - bottom) / 2000), top - bottom);
      const center = Math.min(Math.max((low + high) / 2, bottom + span / 2), top - span / 2);
      const full = span >= (top - bottom) * 0.999;
      get().configure(full ? { center: null, span: null } : { center, span });
    },
    fullSpan: () => get().configure({ center: null, span: null }),
    display: (patch) => {
      const { quantity, live, refDb, dbPerDiv } = get();
      set(patch);
      if (!patch.quantity || patch.quantity === quantity || !live) return;
      // Same picture, other unit: move the reference by the resolution bandwidth, in whole divisions.
      const shift = Math.round((10 * Math.log10(live.enbw_hz)) / dbPerDiv) * dbPerDiv;
      set({ refDb: refDb + (patch.quantity === "density" ? -shift : shift) });
    },
    addSignal: (type) => {
      const { signals, live, fs, iq } = get();
      const id = Math.max(0, ...signals.map((s) => s.id)) + 1;
      const middle = live ? (live.low + live.high) / 2 : iq ? 0 : fs / 4;
      change({ signals: [...signals, signal(id, { type, frequency: middle, frequencyEnd: middle + fs / 20, symbolRate: fs / 20 })] });
      return id;
    },
    editSignal: (id, patch) => change({ signals: get().signals.map((s) => (s.id === id ? { ...s, ...patch } : s)) }),
    removeSignal: (id) => change({ signals: get().signals.filter((s) => s.id !== id) }),
    run: () => {
      if (get().running) return;
      change({ running: true, wanted: true, sweepIndex: get().sweepIndex + 1 });
    },
    stop: () => set({ running: false, wanted: false }),
    pause: () => set({ running: false }),
    single: () => change({ running: false, wanted: false, sweepIndex: get().sweepIndex + 1 }),
    hold: () => {
      const { live, held } = get();
      if (live) set({ held: [...held, live].slice(-3) });
    },
    releaseHeld: () => set({ held: [] }),
    setCursor: (which, frequency) => set({ cursors: { ...get().cursors, [which]: frequency } }),
    save: async (picture) => {
      const { sweepIndex } = get(); // the sweep moves on while the file is written
      try {
        const content = await (picture ? picture() : sweepCsv(request()));
        await saveFile(`spectrum-sweep-${sweepIndex}.${picture ? "png" : "csv"}`, content);
      } catch (e) {
        set({ error: e instanceof Error ? e.message : String(e) });
      }
    },
  };
});

/** What to add to a level in dB to get the quantity on screen. */
export const offsetDb = (quantity: Quantity, enbwHz: number): number =>
  quantity === "density" ? -10 * Math.log10(enbwHz) : 0;

/** The strongest displayed point within `reach` Hz, so a click near a narrow tone lands on it. */
export function strongestNear(trace: Trace, frequency: number, reach: number): number {
  const near = trace.peaks.filter((p) => Math.abs(p.frequency - frequency) <= reach);
  if (near.length) return near.reduce((a, b) => (b.level_db > a.level_db ? b : a)).frequency;
  let best = -1;
  trace.x.forEach((f, i) => {
    if (Math.abs(f - frequency) <= reach && (best < 0 || trace.levelDb[i]! > trace.levelDb[best]!)) best = i;
  });
  return best < 0 ? frequency : trace.x[best]!;
}

/** A cursor on a listed peak reads the peak itself, between the bins, so both always agree. */
export function cursorLevel(trace: Trace, frequency: number): number | null {
  const peak = trace.peaks.find((p) => Math.abs(p.frequency - frequency) <= trace.bin_width);
  return peak ? peak.level_db : levelAt(trace, frequency);
}

/** Waterfall colours from just under the noise to just over the strongest signal, in 5 dB steps. */
export function heatRange(waterfall: Waterfall, noiseDb: number | null): [number, number] {
  let high = -Infinity;
  for (const row of waterfall.rows) for (const v of row) if (v > high) high = v;
  const top = 5 * Math.ceil((high + 1) / 5);
  const bottom = noiseDb === null ? top - 60 : 5 * Math.floor((noiseDb - 5) / 5);
  return [Math.min(bottom, top - 20), top];
}

/** Level at a frequency, linear between the displayed points. Null outside the trace. */
export function levelAt(trace: Trace, frequency: number): number | null {
  const { x, levelDb } = trace;
  let [a, b] = [0, x.length - 1];
  if (frequency < x[a]! || frequency > x[b]!) return null;
  while (b - a > 1) {
    const middle = (a + b) >> 1;
    if (x[middle]! <= frequency) a = middle;
    else b = middle;
  }
  const t = (frequency - x[a]!) / (x[b]! - x[a]! || 1);
  return levelDb[a]! * (1 - t) + levelDb[b]! * t;
}
