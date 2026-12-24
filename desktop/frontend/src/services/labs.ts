import type { Packed } from "../types/engine";
import type { EyeView, LinesView, PointsView, Range } from "../types/lab";
import { post, unpack } from "./engine";

const isPacked = (v: object): v is Packed => "dtype" in v && "shape" in v && "data" in v;

/** Packed arrays become typed arrays, eye traces one array per trace. Everything else stays as it is. */
export function decode(value: unknown): unknown {
  if (value === null || typeof value !== "object") return value;
  if (Array.isArray(value)) return value.map(decode);
  if (isPacked(value)) {
    const flat = unpack(value);
    if (value.shape.length < 2) return flat;
    const [count, width] = value.shape as [number, number];
    return Array.from({ length: count }, (_, i) => flat.subarray(i * width, (i + 1) * width));
  }
  const out = Object.fromEntries(Object.entries(value).map(([k, v]) => [k, decode(v)]));
  if (out.type === "eye") {
    const { series, ...rest } = out as { series: { name: string; y: Float32Array[] }[] };
    return { ...rest, series: series.map((s) => ({ name: s.name, rows: s.y })) } as unknown as EyeView;
  }
  return out as unknown as LinesView | PointsView;
}

export async function runLab<R>(name: string, spec: object, ranges: Record<string, Range> = {}): Promise<R> {
  return decode(await (await post(`/labs/${name}`, { spec, ranges })).json()) as R;
}

/** Every point of one plot, as computed. */
export async function labTable(name: string, spec: object, plot: string): Promise<Blob> {
  return (await post(`/labs/${name}/table.csv`, { spec, plot })).blob();
}
