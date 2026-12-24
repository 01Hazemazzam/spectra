import type { LinesView, Range, Series } from "../types/lab";

/** First index with x[i] >= value. */
export function lowerBound(x: ArrayLike<number>, value: number): number {
  let low = 0;
  let high = x.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (x[middle]! < value) low = middle + 1;
    else high = middle;
  }
  return low;
}

/** The displayed point nearest to `at`. Null outside the data or in a gap. */
export function nearest(s: Series, at: number): { x: number; y: number } | null {
  if (!s.x.length) return null;
  let i = Math.min(lowerBound(s.x, at), s.x.length - 1);
  if (i > 0 && at - s.x[i - 1]! < s.x[i]! - at) i -= 1;
  const y = s.y[i]!;
  return Number.isFinite(y) ? { x: s.x[i]!, y } : null;
}

export function fullRange(view: LinesView): Range {
  const [low, high] = view.x_range;
  // Stems at the border need room; so does a single point.
  const room = view.shape === "stem" || high === low ? 0.04 * (high - low || 1) : 0;
  return [low - room, high + room];
}

/**
 * Height of the plot: all visible points with some room. In dB only the top `depth` dB are shown,
 * because rounding errors of a clean signal lie at −300 dB and would flatten everything of interest.
 */
export function heightOf(view: LinesView, [low, high]: Range, depth = 100): Range {
  let bottom = Infinity;
  let top = -Infinity;
  for (const { x, y } of view.series)
    // Unsorted when traces are overlaid; then the range is infinite and every point counts.
    for (let i = low === -Infinity ? 0 : Math.max(lowerBound(x, low) - 1, 0); i < x.length && x[i]! <= high; i++) {
      const v = y[i]!;
      if (!Number.isFinite(v)) continue;
      if (v < bottom) bottom = v;
      if (v > top) top = v;
    }
  if (view.shape === "stem") [bottom, top] = [Math.min(bottom, 0), Math.max(top, 0)];
  if (!(top >= bottom)) return [0, 1];
  if (view.y_unit.startsWith("dB")) bottom = Math.max(bottom, top - depth);
  const room = 0.06 * (top - bottom) || Math.abs(top) * 0.1 || 1;
  return [bottom - room, top + room];
}

/** Only the in-phase or only the quadrature part of a plot that has both. */
export const component = (view: LinesView, part: "I" | "Q"): LinesView => ({ ...view, series: view.series.filter((s) => s.name.endsWith(part)) });

/**
 * Trace colour of every series. A signal keeps its colour on every screen: what is received or
 * produced takes the first, what was sent or put in takes the second. The others fill up in order,
 * so no two series of a plot share one.
 */
export function traceNumbers(names: readonly string[], first = 0, count = 4): number[] {
  const used = new Set<number>();
  const wanted = names.map((n) => (/^(Received|Output)/.test(n) ? 0 : /^(Sent|Input)/.test(n) ? 1 : null));
  const out = wanted.map((w) => (w === null || used.has(w) ? null : (used.add(w), w)));
  return out.map((n) => {
    if (n !== null) return n;
    let next = first;
    while (used.has(next % count) && used.size < count) next += 1;
    used.add(next % count);
    return next % count;
  });
}

/** Stems as one line with gaps: 0 → value, gap, 0 → value … */
export function stems({ x, y }: Series): { x: Float64Array; y: Float32Array } {
  const sx = new Float64Array(3 * x.length);
  const sy = new Float32Array(3 * x.length);
  for (let i = 0; i < x.length; i++) {
    sx.fill(x[i]!, 3 * i, 3 * i + 3);
    sy.set([0, y[i]!, NaN], 3 * i);
  }
  return { x: sx, y: sy };
}
