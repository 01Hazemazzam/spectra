/** Studies: long comparisons that run in the background, and their stored records. */
export type StudyKind = "ber" | "link" | "roc" | "convergence" | "classifier";
export type Count = { errors: number; total: number; rate: number | null; low: number; high: number };
export type Metric = { name: string; value: number | null; unit: string };

export type RatePoint = {
  ebn0_db: number; ber: Count; ser: Count; evm: number | null; ber_theory: number; ser_theory?: number | null;
  frames?: number; missed?: number; frame_errors?: number;
};
export type RocPoint = { pfa_nominal: number; pfa: Count; pd: Count; pd_theory: number };
export type ConvergenceResult = {
  sample: number[]; history_sample: number[]; runs: number;
  curves: { algorithm: string; label: string; excess_mse_db: (number | null)[]; misalignment_db: (number | null)[]; settled_db: number; settling_sample: number | null }[];
};
export type ClassifierResult = {
  schemes: string[]; accuracy: number; accuracy_by_esn0: [number, number][]; confusion: number[][]; test_signals: number; feature_importance: Record<string, number>;
};
export type StudyResult = { points: RatePoint[] } | { points: RocPoint[] } | ConvergenceResult | ClassifierResult;

export type Case = { label: string; spec: Record<string, unknown> };
export type Plan = { kind: StudyKind; cases: Case[] };
/** While a study runs, the last entry is the growing result of the current case. */
export type CaseResult = { result: StudyResult; seconds?: number; summary?: Metric[] };
export type Job = {
  id: string; kind: StudyKind; labels: string[]; state: "queued" | "running" | "done" | "cancelled" | "failed"; fraction: number; seconds: number;
  partial: { cases: CaseResult[] } | null; result: { cases: CaseResult[] } | null; error: string | null;
};

export type CaseRecord = { label: string; algorithm: string; channel: string; seed: string; spec: Record<string, unknown>; seconds: number | null; summary: Metric[]; result: unknown };
export type ExperimentRecord = {
  id: string; name: string; notes: string; created: string; kind: string; cases: CaseRecord[]; screen: Record<string, unknown> | null; imported: boolean;
  conditions: { spectra: string; numpy: string; scipy: string; python: string; system: string; workers: number | null };
};
export type ExperimentOverview = {
  id: string; name: string; notes: string; created: string; kind: string; imported: boolean; finished: boolean; version: string; seconds: number;
  cases: Omit<CaseRecord, "spec" | "result">[]; problem?: undefined;
} | { id: string; problem: string };
export type Example = { id: string; name: string; text: string; kind: StudyKind; cases: Case[] };
export type EngineSettings = {
  max_samples: number; workers: number | null; workers_now: number; workers_automatic: number; processor_threads: number; folder: string;
};
export type SelfCheck = { version: string; ok: boolean; checks: Record<string, { ok: boolean; detail: string; seconds: number }> };
