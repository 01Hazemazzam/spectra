import { type ReactNode, useMemo, useState } from "react";
import type { EyeView, LinesView } from "../types/lab";
import { LinePlot } from "./LinePlot";

/** Overlaid symbol periods. One long line with gaps draws much faster than hundreds of traces. */
export function EyePlot({ name, title, view, series, table, choice, className }: {
  name: string; title: string; view: EyeView; series: string; table?: () => Promise<Blob>; choice?: ReactNode; className?: string;
}) {
  const [range, setRange] = useState<[number, number] | null>(null);
  const rows = view.series.find((s) => s.name === series)?.rows ?? view.series[0]!.rows;
  const lines = useMemo((): LinesView => {
    const width = view.x.length;
    const x = new Float64Array(rows.length * (width + 1));
    const y = new Float32Array(x.length);
    rows.forEach((row, i) => {
      x.set(view.x, i * (width + 1));
      x[(i + 1) * (width + 1) - 1] = view.x[width - 1]!;
      y.set(row, i * (width + 1));
      y[(i + 1) * (width + 1) - 1] = NaN;
    });
    return {
      type: "lines", shape: "line", points: x.length, x_range: [view.x[0]!, view.x[width - 1]!], x_name: "Time", x_unit: "symbols", y_name: view.y_name, y_unit: view.y_unit,
      series: [{ name: series, x, y }],
    };
  }, [view, rows, series]);
  return <LinePlot name={name} title={title} view={lines} overlay={[view.x[0]!, view.x[view.x.length - 1]!]} range={range ?? undefined} onZoom={setRange}
    note={`${rows.length} traces`} choice={choice} {...(table && { table })} {...(className && { className })} />;
}
