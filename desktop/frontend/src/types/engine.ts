export type Packed = { dtype: "f4" | "f8"; shape: number[]; data: string };

export type Component = {
  kind: "sine" | "cosine" | "square" | "triangle" | "sawtooth" | "chirp" | "impulse" | "noise";
  frequency?: number;
  amplitude?: number;
  frequency_end?: number;
  power?: number;
};

export type Carrier = {
  scheme: string;
  frequency: number;
  power_db: number;
  sps: number;
  rolloff: number;
  burst_period: number | null;
  burst_duty: number;
};

export type Scene = {
  fs: number;
  iq: boolean;
  components: Component[];
  carriers: Carrier[];
  seed: number;
};

export type AnalyzerSettings = {
  fft_size: number;
  window: "rectangular" | "hann" | "hamming" | "blackman" | "kaiser";
  beta: number;
  overlap: number;
  averages: number;
  detector: "mean" | "median" | "max" | "min";
  center: number | null;
  span: number | null;
  peak_threshold_db: number;
  peak_excursion_db: number;
  max_peaks: number;
  occupied_fraction: number;
  waterfall_rows: number;
};

export type Peak = { frequency: number; level_db: number; snr_db: number };

export type TraceResponse = {
  freqs: Packed;
  level_db: Packed;
  bins: number;
  low: number;
  high: number;
  bin_width: number;
  enbw_hz: number;
  averages: number;
  record_seconds: number;
  total_power_db: number;
  span_power_db: number;
  noise_psd_db: number | null;
  peaks: Peak[];
  occupied: { width: number; low: number; high: number } | null;
  waterfall: Packed | null;
};

export type SweepResponse = { sweep: number; traces: TraceResponse[]; compute_ms: number };

export type Health = {
  status: string;
  version: string;
  cpu_count: number;
  max_samples: number;
};
