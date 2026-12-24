import type { Range } from "../types/lab";

/** One measured point. `low` and `high` are the 95 % interval. */
export type CurvePoint = { x: number; y: number | null; low?: number | undefined; high?: number | undefined; text: string };
export type Curve = {
  name: string; points: CurvePoint[];
  /** Exact values, drawn as a dashed line in the same colour. */
  theory?: { x: number; y: number }[] | undefined;
};
export type Axis = { name: string; unit?: string; log?: boolean; range?: Range };

const usable = (v: number | null | undefined, log: boolean | undefined): v is number => v !== null && v !== undefined && Number.isFinite(v) && (!log || v > 0);

/** Everything measured is inside. Theory far below the last measured rate is not followed. */
export function extent(curves: readonly Curve[], axis: Axis, get: "x" | "y"): Range {
  if (axis.range) return axis.log ? [Math.log10(axis.range[0]), Math.log10(axis.range[1])] : axis.range;
  const values = curves.flatMap((c) => c.points.flatMap((p) => (get === "x" ? [p.x] : [p.y, p.y === 0 && axis.log ? p.high : null]))).filter((v) => usable(v, axis.log));
  if (!values.length) return axis.log ? [-3, 0] : [0, 1];
  const scaled = values.map((v) => (axis.log ? Math.log10(v) : v));
  const [low, high] = [Math.min(...scaled), Math.max(...scaled)];
  const room = Math.max((high - low) * 0.05, axis.log ? 0.08 : high === low ? 1 : 0);
  return get === "y" && !axis.log && low >= 0 ? [0, high + room] : [low - room, high + room];
}

/** The numbers behind the plot as a table. Fields with a comma or a quote are quoted. */
export function curveTable(curves: readonly Curve[], x: Axis, y: Axis): Blob {
  const cell = (v: string | number | null | undefined) => (v === null || v === undefined ? "" : typeof v === "string" && /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : String(v));
  const title = (a: Axis) => (a.unit ? `${a.name} (${a.unit})` : a.name);
  const rows = curves.flatMap((c) => c.points.map((p) => [c.name, p.x, p.y, p.low, p.high, c.theory?.find((t) => t.x === p.x)?.y]));
  return new Blob([[["case", title(x), title(y), "95 % from", "95 % to", "theory"], ...rows].map((r) => r.map(cell).join(",")).join("\n") + "\n"], { type: "text/csv" });
}
