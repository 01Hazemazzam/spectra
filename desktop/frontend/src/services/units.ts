const PREFIXES: [number, string][] = [
  [1e9, "G"],
  [1e6, "M"],
  [1e3, "k"],
  [1, ""],
  [1e-3, "m"],
  [1e-6, "µ"],
  [1e-9, "n"],
];
const FACTORS: Record<string, number> = {
  G: 1e9, M: 1e6, k: 1e3, K: 1e3, "": 1, m: 1e-3, µ: 1e-6, u: 1e-6, n: 1e-9,
};

/** 1234567 → "1.234567 M". `resolution` is the smallest step worth showing. */
export function si(value: number, unit = "", resolution?: number, digits = 4): string {
  if (!Number.isFinite(value)) return "–";
  const size = Math.abs(value);
  const [factor, prefix] =
    size === 0 ? [1, ""] : (PREFIXES.find(([f]) => size >= f * 0.99999999) ?? [1e-9, "n"]);
  const scaled = value / factor;
  const decimals =
    resolution === undefined
      ? Math.max(0, digits - 1 - Math.floor(Math.log10(Math.abs(scaled) || 1)))
      : Math.max(0, Math.ceil(-Math.log10(resolution / factor) - 1e-9));
  let text = scaled.toFixed(Math.min(decimals, 9));
  if (resolution === undefined && text.includes(".")) text = text.replace(/\.?0+$/, "");
  return `${text.replace("-", "−")}${unit || prefix ? "\u202f" : ""}${prefix}${unit}`;
}

/** Reads "200k", "1.5 MHz", "−3e3", "20 ms". Returns null for anything else. */
export function parseSi(text: string, unit = ""): number | null {
  let t = text.trim().replace(/[−–]/g, "-").replace(/[\s\u202f]/g, "").replace(",", ".");
  if (unit && t.toLowerCase().endsWith(unit.toLowerCase())) t = t.slice(0, -unit.length);
  const m = /^([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)([GMkKmµun]?)$/.exec(t);
  if (!m) return null;
  return Number(m[1]) * FACTORS[m[2]!]!;
}

/** Round tick positions with about `count` steps between low and high. */
export function ticks(low: number, high: number, count = 10): number[] {
  const raw = (high - low) / count;
  if (!(raw > 0) || !Number.isFinite(raw)) return [];
  const size = 10 ** Math.floor(Math.log10(raw));
  const step = size * ([1, 2, 5, 10].find((m) => m * size >= raw * 0.8) ?? 10);
  const first = Math.ceil(low / step - 1e-9);
  const last = Math.floor(high / step + 1e-9);
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step || 0);
}

/** Ticks with one prefix for the whole axis: bare numbers, and the unit for the title. */
export function axisTicks(low: number, high: number, unit: string, count = 10) {
  const top = Math.max(Math.abs(low), Math.abs(high));
  const [factor, prefix] = PREFIXES.find(([f]) => top >= f * 0.99999999) ?? [1, ""];
  const values = ticks(low, high, count);
  const labels = values.map((v) => String(+(v / factor).toPrecision(9)).replace("-", "−"));
  return { values, labels, unit: prefix + unit };
}

export const decibel = (v: number, decimals = 1): string => v.toFixed(decimals).replace("-", "−");
