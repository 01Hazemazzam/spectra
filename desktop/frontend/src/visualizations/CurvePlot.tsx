import { type ReactNode, useMemo } from "react";
import { type Axis, type Curve, curveTable, extent } from "./curves";
import { Panel } from "./Panel";
import { Plot } from "./Plot";
import { usePlotTheme } from "./theme";
import { useZoom } from "./zoom";

const MARGIN = { l: 66, r: 20, t: 10, b: 44 };
const SYMBOLS = ["circle", "square", "diamond", "triangle-up"];

/** Measured points with their 95 % intervals and the exact theory, for a few cases. */
export function CurvePlot({ name, title, curves, x, y, note, tabs, joined = false, className }: {
  name: string; title: string; curves: Curve[]; x: Axis; y: Axis; note?: string | undefined; tabs?: ReactNode;
  /** Connect the points, where no theory shows the way between them. */
  joined?: boolean; className?: string;
}) {
  const theme = usePlotTheme();
  const all = useMemo(() => ({ x: extent(curves, x, "x"), y: extent(curves, y, "y") }), [curves, x, y]);
  const { view, on, handlers } = useZoom(all, MARGIN);

  const [data, layout] = useMemo(() => {
    const data = curves.flatMap((c, i): object[] => {
      const color = theme.traces[i % theme.traces.length];
      const seen = c.points.filter((p) => p.y !== null && !(y.log && p.y === 0));
      const none = y.log ? c.points.filter((p) => p.y === 0 && p.high) : [];
      const bars = seen.some((p) => p.high !== undefined);
      const hover = { hoverinfo: "text", hoverlabel: theme.hover };
      return [
        ...(c.theory?.length ? [{ type: "scatter", mode: "lines", x: c.theory.map((p) => p.x), y: c.theory.map((p) => p.y), line: { color, width: 1.1, dash: "dash" }, hoverinfo: "skip" }] : []),
        {
          type: "scatter", mode: joined || !c.theory?.length ? "lines+markers" : "markers", x: seen.map((p) => p.x), y: seen.map((p) => p.y), text: seen.map((p) => p.text), ...hover,
          line: { color, width: 1.25 }, marker: { color, size: 7, symbol: SYMBOLS[i % 4] },
          ...(bars && { error_y: { type: "data", symmetric: false, array: seen.map((p) => (p.high ?? p.y!) - p.y!), arrayminus: seen.map((p) => p.y! - (p.low ?? p.y!)), color, thickness: 1, width: 3 } }),
        },
        ...(none.length ? [{ type: "scatter", mode: "markers", x: none.map((p) => p.x), y: none.map((p) => p.high), text: none.map((p) => p.text), ...hover, marker: { color, size: 9, symbol: "arrow-down-open" } }] : []),
      ];
    });
    const axis = (a: Axis, range: readonly number[]) => ({
      ...theme.axis, range, uirevision: range.join("|"), title: { text: a.unit ? `${a.name} (${a.unit})` : a.name, font: theme.title, standoff: 6 },
      ...(a.log && { type: "log", exponentformat: "power", ...(range[1]! - range[0]! > 1.2 && { dtick: 1 }) }),
    });
    return [data, {
      margin: MARGIN, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, showlegend: false, hovermode: "closest", dragmode: "zoom",
      font: theme.reading, uirevision: "fixed", xaxis: axis(x, view.x), yaxis: axis(y, view.y),
    }];
  }, [curves, theme, view, x, y, joined]);

  return (
    <Panel name={name} title={title} tabs={tabs} {...(note && { note })} {...(className && { className })} table={async () => curveTable(curves, x, y)}
      legend={curves.map((c, i) => ({ name: c.name, color: theme.traces[i % 4]! }))}>
      <div className="absolute inset-0" tabIndex={0} role="group" aria-label={`${title}. Plus and minus zoom, arrow keys pan, Home shows everything.`} {...handlers}>
        <Plot name={name} className="size-full" data={data} layout={layout} on={on} label={`${title} against ${x.name}: ${curves.map((c) => c.name).join(", ")}`} />
      </div>
    </Panel>
  );
}
