/** Decoded answers of `/labs/<name>`. */
export type Series = { name: string; x: Float64Array; y: Float32Array };
export type LinesView = {
  type: "lines"; series: Series[]; shape: "line" | "stem";
  /** Length of the complete data, before thinning for the screen. */
  points: number;
  /** First and last x of the complete data; the series may hold only the zoomed part. */
  x_range: Range;
  x_name: string; x_unit: string; y_name: string; y_unit: string;
};
export type PointsView = { type: "points"; name: string; series: { name: string; i: Float32Array; q: Float32Array; points: number }[] };
export type EyeView = { type: "eye"; x: Float64Array; series: { name: string; rows: Float32Array[] }[]; y_name: string; y_unit: string };
export type View = LinesView | PointsView | EyeView;
export type Range = [number, number];
export type Rate = { errors: number; total: number };
