import { type ReactNode, useMemo, useRef, useState } from "react";
import { quantity } from "../services/units";
import type { LinesView, Range } from "../types/lab";
import { fullRange, heightOf, lowerBound, nearest, stems, traceNumbers } from "./lines";
import { Panel } from "./Panel";
import { Plot } from "./Plot";
import { MARGIN, ticksOf, usePlotTheme } from "./theme";

const TOP = 8;
const BOTTOM = 44;

type Props = {
  name: string;
  title: string;
  view: LinesView;
  range?: Range | undefined;
  onZoom: (range: Range | null) => void;
  table?: () => Promise<Blob>;
  /** Fixed height of the scale. By default it follows the visible data. */
  height?: Range;
  /** Decibels shown below the highest point. */
  depth?: number;
  /** Series drawn as a thin dashed reference in neutral ink: limits, theory, ideal. */
  references?: readonly string[];
  /** Trace colour of the first series, so a signal keeps its colour across plots. */
  first?: number;
  note?: string;
  /** Many traces over the same stretch of the axis, as in an eye diagram. The value is that stretch. */
  overlay?: Range;
  /** Controls next to the title. */
  choice?: ReactNode;
  /** Tabs in place of the title, for a panel with several plots. */
  tabs?: ReactNode;
  className?: string;
};

/**
 * Any quantity against one axis. Drag to zoom, wheel to zoom around the pointer, Shift and wheel to
 * pan, double-click for everything. The engine sends new points for the visible part, so a zoom
 * shows real detail. With the keyboard: + and −, arrow keys, Home.
 */
export function LinePlot({ name, title, view, range, onZoom, table, height, depth, references = [], first = 0, note, overlay, choice, tabs, className }: Props) {
  const theme = usePlotTheme();
  const wheel = useRef(0);
  const [pointer, setPointer] = useState<number | null>(null);
  const everything = overlay ?? fullRange(view);
  const [low, high] = range ?? everything;

  const colors = useMemo(() => {
    const numbers = traceNumbers(view.series.filter((s) => !references.includes(s.name)).map((s) => s.name), first);
    return view.series.map((s) => (references.includes(s.name) ? theme.ink2 : theme.traces[numbers.shift()!]!));
  }, [view, theme, first, references]);

  const [data, layout] = useMemo(() => {
    const x = ticksOf(low, high, view.x_unit);
    const [bottom, top] = height ?? heightOf(view, overlay ? [-Infinity, Infinity] : [low, high], depth);
    const y = ticksOf(bottom, top, view.y_unit, 6);
    const traces = view.series.flatMap((s, i): object[] => {
      const color = colors[i];
      if (view.shape === "stem") {
        const crowded = lowerBound(s.x, high) - lowerBound(s.x, low) > 120;
        const symbol = i ? "circle-open" : "circle";
        return [
          { type: "scatter", mode: "lines", ...stems(s), line: { color, width: 1 }, hoverinfo: "skip" },
          // Many heads would run into one thick line that hides the stems.
          ...(crowded ? [] : [{ type: "scatter", mode: "markers", x: s.x, y: s.y, marker: { color, size: i ? 9 : 5, symbol }, hoverinfo: "skip" }]),
        ];
      }
      const dash = references.includes(s.name) ? "dash" : "solid";
      return [{ type: "scatter", mode: "lines", name: s.name, x: s.x, y: s.y, line: { color, width: overlay ? 0.6 : 1.25, dash }, opacity: overlay ? 0.45 : 1, hoverinfo: "skip" }];
    });
    return [traces, {
      margin: { ...MARGIN, r: 16, t: TOP, b: BOTTOM }, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, showlegend: false,
      hovermode: false, dragmode: "zoom", font: theme.reading, uirevision: "fixed",
      xaxis: {
        ...theme.axis, range: [low, high], ...x.axis, uirevision: `${low}|${high}`,
        title: { text: x.unit ? `${view.x_name} (${x.unit})` : view.x_name, font: theme.title, standoff: 6 },
      },
      yaxis: {
        ...theme.axis, fixedrange: true, range: [bottom, top], ...y.axis, uirevision: `${bottom}|${top}`,
        title: { text: y.unit ? `${view.y_name} (${y.unit})` : view.y_name, font: theme.title, standoff: 6 },
      },
    }];
  }, [view, theme, colors, references, low, high, height, depth, overlay]);

  const show = (a: number, b: number) => {
    const [start, end] = everything;
    const span = Math.min(b - a, end - start);
    if (!(span > (end - start) * 1e-7)) return;
    if (span > (end - start) * 0.999) return onZoom(null);
    const from = Math.min(Math.max(a, start), end - span);
    onZoom([from, from + span]);
  };
  const act = useRef(show);
  act.current = show;
  const on = useMemo(() => ({
    plotly_relayout: (e: Record<string, number>) => {
      const [a, b] = [e["xaxis.range[0]"], e["xaxis.range[1]"]];
      if (a !== undefined && b !== undefined) act.current(a, b);
    },
  }), []);

  const place = (e: React.MouseEvent<HTMLElement>) => {
    const area = e.currentTarget.getBoundingClientRect();
    return (e.clientX - area.left - MARGIN.l) / (area.width - MARGIN.l - 16);
  };
  const zoomAt = (at: number, factor: number) => {
    const next = (high - low) * factor;
    const from = low + at * (high - low) - at * next;
    show(from, from + next);
  };
  const pan = (share: number) => show(low + share * (high - low), high + share * (high - low));
  const onWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    if (performance.now() - wheel.current < 60) return;
    wheel.current = performance.now();
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return pan(0.1 * Math.sign(e.deltaX || e.deltaY));
    zoomAt(Math.min(Math.max(place(e), 0), 1), e.deltaY > 0 ? 1.25 : 0.8);
  };
  const onKeyDown = (e: React.KeyboardEvent) => {
    const action = {
      "+": () => zoomAt(0.5, 0.5), "=": () => zoomAt(0.5, 0.5), "-": () => zoomAt(0.5, 2),
      ArrowLeft: () => pan(-0.2), ArrowRight: () => pan(0.2), Home: () => onZoom(null),
    }[e.key];
    if (!action) return;
    e.preventDefault();
    action();
  };

  const at = pointer === null ? null : low + pointer * (high - low);
  const hits = at === null || overlay ? [] : view.series.map((s) => nearest(s, at));
  const under = hits.find((h) => h !== null);
  const reading = under && (
    <>
      {quantity(under.x, view.x_unit, (high - low) / 2000)}
      {hits.map((h, i) => h && <span key={view.series[i]!.name}>{"  "}{view.series.length > 1 && <span className="text-ink-3">{view.series[i]!.name} </span>}{quantity(h.y, view.y_unit)}</span>)}
    </>
  );

  return (
    <Panel name={name} title={title} {...(note && { note })} {...(table && { table })} choice={choice} tabs={tabs} {...(className && { className })} reading={reading}
      legend={view.series.map((s, i) => ({ name: s.name, color: colors[i]! }))}>
      <div className="absolute inset-0" tabIndex={0} role="group" aria-label={`${title}. Plus and minus zoom, arrow keys pan, Home shows everything.`}
        onKeyDown={onKeyDown} onWheel={onWheel} onDoubleClick={() => onZoom(null)}
        onPointerMove={(e) => { const p = place(e); setPointer(p >= 0 && p <= 1 ? p : null); }} onPointerLeave={() => setPointer(null)}>
        <Plot name={name} className="size-full" data={data} layout={layout} on={on as never}
          label={`${title}: ${view.series.map((s) => s.name).join(", ")}, ${quantity(low, view.x_unit)} to ${quantity(high, view.x_unit)}`} />
        {pointer !== null && under && (
          <span aria-hidden className="pointer-events-none absolute w-px bg-ink-3"
            style={{ top: TOP, bottom: BOTTOM, left: `calc(${MARGIN.l}px + (100% - ${MARGIN.l + 16}px) * ${pointer})` }} />
        )}
      </div>
    </Panel>
  );
}
