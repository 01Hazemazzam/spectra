import type { Case, StudyKind } from "../types/study";
import { schemeName } from "./schemes";

/** What each study answers, in the words of the interface. */
export const STUDIES: Record<StudyKind, { name: string; about: string }> = {
  ber: { name: "BER, ideal receiver", about: "Bit and symbol errors against Eb/N0, compared with the exact theory." },
  link: { name: "BER, full receiver", about: "The Communication Receiver with its own timing, carrier and channel estimates." },
  roc: { name: "Detector ROC", about: "How often a detector finds a signal, against how often it raises a false alarm." },
  convergence: { name: "Adaptive learning", about: "Mean learning curves of adaptive filters that copy the same unknown system." },
  classifier: { name: "Modulation classifier", about: "Trains a random forest and measures it on signals it has never seen." },
};
export const isStudy = (kind: string): kind is StudyKind => kind in STUDIES;
export const kindName = (kind: string): string => (isStudy(kind) ? STUDIES[kind].name : "Laboratory");

/** Colours are assigned in fixed order, and there are four of them. */
export const MAX_CASES = 4;

/** Rounded to 1e-6 so that 0.1 steps stay readable. Never more than the engine accepts. */
export function grid(first: number, last: number, step: number): number[] {
  const count = Math.min(Math.floor((last - first) / step + 1e-9) + 1, 100);
  return Array.from({ length: Math.max(count, 1) }, (_, i) => Math.round((first + i * step) * 1e6) / 1e6);
}
export const gridOf = (values: number[]) => ({ first: values[0]!, last: values[values.length - 1]!, step: values.length > 1 ? Math.round((values[1]! - values[0]!) * 1e6) / 1e6 : 1 });

const TIMING = { preamble: "preamble timing", "oerder-meyr": "Oerder-Meyr", gardner: "" } as const;

/** A short name that says what is special about a case. */
export function autoLabel(kind: StudyKind, spec: Record<string, unknown>): string {
  const s = spec as Record<string, any>; // the engine checks specifications
  switch (kind) {
    case "ber": {
      const more = s.scheme.endsWith("fsk") ? (s.fsk_coherent ? "coherent" : "non-coherent") : s.fading === "none" ? "" : s.fading === "rayleigh" ? "Rayleigh" : `Rician ${s.k_factor_db} dB`;
      return schemeName(s.scheme) + (more && `, ${more}`);
    }
    case "link": {
      const r = s.link.receiver;
      const parts = [schemeName(r.frame.scheme), r.equalizer === "none" ? "no equaliser" : r.equalizer.toUpperCase(), TIMING[r.timing as keyof typeof TIMING], r.phase === "pilots" ? "" : r.phase === "none" ? "no tracking" : "decisions"];
      return parts.filter(Boolean).join(", ");
    }
    case "roc":
      return s.detector === "energy" ? `Energy, ${s.samples} samples, ${s.snr_db} dB` : `${s.detector.slice(5).toUpperCase()}-CFAR, ${s.train} cells, ${s.snr_db} dB`;
    case "convergence":
      return s.colour ? `Input colour ${s.colour}` : "White input";
    case "classifier":
      return `${s.symbols} symbols, ${s.trees} trees`;
  }
}

/** The first free name: "QPSK", "QPSK (2)", … */
export function freeLabel(wanted: string, taken: readonly string[]): string {
  for (let i = 1; ; i++) {
    const name = i === 1 ? wanted : `${wanted} (${i})`;
    if (!taken.includes(name)) return name;
  }
}

export const DEFAULTS: Record<StudyKind, Record<string, unknown>> = {
  ber: { scheme: "qpsk", ebn0_db: grid(0, 9, 1), mode: "waveform", fading: "none", k_factor_db: 6, sps: 8, rolloff: 0.25, span: 16, fsk_h: 1, fsk_coherent: false, min_errors: 200, max_bits: 2_000_000, chunk_symbols: 20_000, seed: 1 },
  link: {
    link: {
      symbol_rate: 1e6, guard_symbols: 32, seed: 1, ebn0_db: 10,
      receiver: {
        frame: { scheme: "qpsk", payload_symbols: 2000, pilot_spacing: 16, sps: 8, rolloff: 0.25, span: 16 }, coarse_cfo: true, timing: "gardner", timing_bandwidth: 0.005,
        fine_cfo: true, channel_taps: 8, precursors: 3, equalizer: "mmse", equalizer_taps: 31, phase: "pilots", phase_bandwidth: 0.01, detection_threshold: 0.1,
      },
      channel: {
        paths: [{ delay_s: 0, power_db: 0, phase_deg: 0 }], fading: "none", k_factor_db: 8, doppler_hz: 0, timing_offset: 0, clock_ppm: 0, cfo_hz: 500, phase_deg: 0,
        phase_noise_hz: 0, interferers: [], impulse_probability: 0, impulse_power_db: 20, snr_db: null, seed: 0,
      },
    },
    ebn0_db: grid(0, 10, 2), min_errors: 200, min_frames: 20, max_frames: 60,
  },
  roc: { detector: "energy", signal: "constant", samples: 100, train: 16, snr_db: -5, pfa: Array.from({ length: 25 }, (_, i) => +(1e-3 * 900 ** (i / 24)).toPrecision(6)), trials: 100_000, seed: 1 },
  convergence: {
    filters: [["lms", 0.01], ["nlms", 0.5], ["rls", 0.1]].map(([algorithm, mu]) => ({ algorithm, taps: 16, mu, forgetting: 0.999, delta: 0.01, snapshots: 200 })),
    samples: 2000, runs: 50, snr_db: 30, colour: 0, seed: 1,
  },
  classifier: {
    schemes: ["bpsk", "qpsk", "8psk", "16qam", "64qam", "2ask", "4ask", "2fsk", "4fsk"], esn0_db: [0, 5, 10, 15, 20], symbols: 1024, sps: 8, rolloff: 0.35, max_cfo: 0.01,
    train_per_class: 60, test_per_class: 40, trees: 200, seed: 1,
  },
};

export const plainCases = (cases: readonly Case[]): Case[] => cases.map(({ label, spec }) => ({ label, spec }));
