import { type ReactNode, useMemo, useState } from "react";
import type { PointsView, Range } from "../types/lab";
import { Panel } from "./Panel";
import { Plot } from "./Plot";
import { usePlotTheme } from "./theme";

const MARGIN = { l: 48, r: 12, t: 8, b: 44 };
/** Fixed marks: they mean the same thing on every screen and are not signal traces. */
const MARKS: Record<string, "cross" | "ring"> = { Ideal: "cross", Zeros: "ring", Poles: "cross" };

/** The complex plane with equal scales: constellations, poles and zeros. Drag to zoom, wheel to zoom, double-click for everything. */
export function PlanePlot({ name, title, view, table, labels, circle = false, plain = false, axes = ["In-phase", "Quadrature"], choice, className }: {
  name: string; title: string; view: PointsView; table?: () => Promise<Blob>;
  /** Bits next to the points of "Ideal". */
  labels?: readonly string[];
  /** The unit circle, for poles and zeros. */
  circle?: boolean;
  axes?: readonly [string, string];
  /** Without its own legend, for small panels that share one. */
  plain?: boolean;
  /** Controls next to the title, for a panel with more than one view. */
  choice?: ReactNode;
  className?: string;
}) {
  const theme = usePlotTheme();
  const [zoom, setZoom] = useState<{ x: Range; y: Range } | null>(null);
  const [under, setUnder] = useState<string | null>(null);
  const reach = useMemo(() => {
    let size = circle ? 1 : 0;
    for (const { i, q } of view.series) for (let n = 0; n < i.length; n++) size = Math.max(size, Math.abs(i[n]!), Math.abs(q[n]!));
    return 1.12 * size || 1;
  }, [view, circle]);
  const colorOf = useMemo(() => {
    let next = 0;
    const colors = view.series.map((s) => (s.name in MARKS ? theme.ink : theme.traces[next++ % theme.traces.length]!));
    return (index: number) => colors[index]!;
  }, [view, theme]);

  const [data, layout] = useMemo(() => {
    const traces = view.series.map((s, n) => {
      const mark = MARKS[s.name];
      const color = colorOf(n);
      const named = mark && labels;
      return {
        type: "scatter", mode: named ? "markers+text" : "markers", name: s.name, x: s.i, y: s.q,
        ...(named && { text: labels, textposition: "top center", textfont: { ...theme.reading, size: labels.length > 16 ? 9 : 11, color: theme.ink } }),
        marker: mark
          ? { symbol: mark === "ring" ? "circle-open" : "x-thin", size: 9, color, line: { color, width: 1.5 } }
          : { size: s.i.length > 1500 ? 2.5 : 4, color, opacity: s.i.length > 300 ? 0.6 : 0.9 },
        hovertemplate: `${s.name}  %{x:.4f}, %{y:.4f}<extra></extra>`,
      };
    });
    const axis = { ...theme.axis, zeroline: true, zerolinecolor: theme.line, zerolinewidth: 1, nticks: 7 };
    return [traces, {
      margin: MARGIN, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, showlegend: false, hovermode: "closest", hoverlabel: theme.hover,
      dragmode: "zoom", font: theme.reading, uirevision: "fixed",
      shapes: circle ? [{ type: "circle", x0: -1, x1: 1, y0: -1, y1: 1, line: { color: theme.ink3, width: 1 }, layer: "below" }] : [],
      xaxis: { ...axis, range: zoom?.x ?? [-reach, reach], constrain: "domain", uirevision: JSON.stringify(zoom ?? reach), title: { text: axes[0], font: theme.title, standoff: 6 } },
      yaxis: { ...axis, range: zoom?.y ?? [-reach, reach], constrain: "domain", scaleanchor: "x", uirevision: JSON.stringify(zoom ?? reach), title: { text: axes[1], font: theme.title, standoff: 4 } },
    }];
  }, [view, theme, colorOf, labels, circle, axes, zoom, reach]);

  const on = useMemo(() => ({
    plotly_relayout: (e: Record<string, number>) => {
      const [a, b, c, d] = ["xaxis.range[0]", "xaxis.range[1]", "yaxis.range[0]", "yaxis.range[1]"].map((k) => e[k]);
      if (a !== undefined && b !== undefined && c !== undefined && d !== undefined) setZoom({ x: [a, b], y: [c, d] });
    },
    plotly_hover: (e: { points: { x: number; y: number }[] }) => {
      const p = e.points[0]!;
      const angle = (Math.atan2(p.y, p.x) * 180) / Math.PI;
      setUnder(`${Math.hypot(p.x, p.y).toFixed(3)} ∠ ${angle.toFixed(1)}°`.replace("-", "−"));
    },
    plotly_unhover: () => setUnder(null),
  }), []);

  const scale = (factor: number) => {
    const { x, y } = zoom ?? { x: [-reach, reach] as Range, y: [-reach, reach] as Range };
    const about = ([a, b]: Range): Range => [(a + b) / 2 - (factor * (b - a)) / 2, (a + b) / 2 + (factor * (b - a)) / 2];
    const next = { x: about(x), y: about(y) };
    setZoom(next.x[1] - next.x[0] >= 2 * reach ? null : next);
  };
  const shift = (dx: number, dy: number) => {
    if (!zoom) return;
    const by = ([a, b]: Range, share: number): Range => [a + share * (b - a), b + share * (b - a)];
    setZoom({ x: by(zoom.x, dx), y: by(zoom.y, dy) });
  };
  const keys: Record<string, () => void> = {
    "+": () => scale(0.7), "=": () => scale(0.7), "-": () => scale(1.4), Home: () => setZoom(null),
    ArrowLeft: () => shift(-0.2, 0), ArrowRight: () => shift(0.2, 0), ArrowUp: () => shift(0, 0.2), ArrowDown: () => shift(0, -0.2),
  };
  const thinned = view.series.find((s) => s.points > s.i.length);

  return (
    <Panel name={name} title={title} reading={under} {...(table && { table })} choice={choice} {...(className && { className })}
      {...(thinned && { note: `${thinned.i.length.toLocaleString("en-US")} of ${thinned.points.toLocaleString("en-US")} shown` })}
      legend={plain ? [] : view.series.map((s, i) => ({ name: s.name, color: colorOf(i), mark: MARKS[s.name] ?? "dot" }))}>
      <div className="absolute inset-0" tabIndex={0} role="group" aria-label={`${title}. Plus and minus zoom, arrow keys pan, Home shows everything.`}
        onKeyDown={(e) => { const act = keys[e.key]; if (act) { e.preventDefault(); act(); } }}
        onWheel={(e) => (e.shiftKey ? shift(0.1 * Math.sign(e.deltaX || e.deltaY), 0) : scale(e.deltaY > 0 ? 1.15 : 0.87))}
        onDoubleClick={() => setZoom(null)}>
        <Plot name={name} className="size-full" data={data} layout={layout} on={on as never} label={`${title}: ${view.series.map((s) => s.name).join(", ")}`} />
      </div>
    </Panel>
  );
}
