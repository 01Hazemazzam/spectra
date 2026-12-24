import { useMemo, useRef, useState } from "react";
import { decibel, si, ticks } from "../../services/units";
import { cursorLevel, levelAt, offsetDb, strongestNear, type Trace, useAnalyzer } from "../../stores/analyzer";
import { Plot } from "../../visualizations/Plot";
import { MARGIN, ticksOf, usePlotTheme } from "../../visualizations/theme";

const DIVISIONS = 10;
const TOP = 10;
const BOTTOM = 26;

/** Next of 1, 1.5, 2, 3, 5, 7, 10 × a power of ten, so the linear scale does not breathe with every sweep. */
const roundUp = (v: number) => {
  const size = 10 ** Math.floor(Math.log10(v));
  return size * ([1, 1.5, 2, 3, 5, 7, 10].find((m) => m * size >= v) ?? 10);
};

export function SpectrumPlot() {
  const theme = usePlotTheme();
  const { live, held, quantity, linear, refDb, dbPerDiv, show, cursors } = useAnalyzer();
  const { setRange, fullSpan, setCursor } = useAnalyzer.getState();
  const wheel = useRef(0);
  const press = useRef({ time: -Infinity, x: 0, y: 0, cursors });
  /** Pointer position as a share of the plot width; null outside. */
  const [pointer, setPointer] = useState<number | null>(null);

  const [data, layout] = useMemo(() => {
    const offset = (t: Trace) => offsetDb(quantity, t.enbw_hz);
    const scale = (db: number) => (linear ? 10 ** (db / 10) : db);
    const line = (t: Trace, i: number) => ({
      type: "scatter", mode: "lines", name: `Trace ${i + 1}`, x: t.x, y: t.levelDb.map((v) => scale(v + offset(t))),
      line: { color: theme.traces[i], width: i === 0 ? 1.25 : 1 },
    });
    const traces: object[] = held.map((t, i) => line(t, i + 1));
    const shapes: object[] = [];
    const notes: object[] = [];
    const axis = ticksOf(live?.low ?? 0, live?.high ?? 1, "Hz");
    if (live) {
      traces.push(line(live, 0));
      const o = offset(live);
      if (show.noise && live.noise_psd_db !== null) {
        const floor = scale(live.noise_psd_db + 10 * Math.log10(live.enbw_hz) + o);
        shapes.push({ type: "line", xref: "paper", x0: 0, x1: 1, y0: floor, y1: floor, line: { color: theme.ink2, width: 1, dash: "dash" } });
        notes.push({ xref: "paper", x: 1, xanchor: "right", y: floor, yanchor: "bottom", yshift: 4, text: "Noise floor", showarrow: false, font: theme.title, bgcolor: theme.screen, borderpad: 1 });
      }
      if (show.occupied && live.occupied) {
        const { low, high } = live.occupied;
        shapes.push({ type: "rect", yref: "paper", x0: low, x1: high, y0: 0, y1: 1, layer: "below", line: { width: 0 }, fillcolor: theme.ink, opacity: 0.07 });
        notes.push({ yref: "paper", y: 0, yanchor: "bottom", x: (low + high) / 2, text: "Occupied band", showarrow: false, font: theme.title });
      }
      const placed = Object.entries(cursors).filter((c): c is [string, number] => c[1] !== null && c[1] >= live.low && c[1] <= live.high);
      if (show.peaks) {
        const near = (f: number) => placed.some(([, c]) => Math.abs(c - f) < 0.015 * (live.high - live.low));
        traces.push({
          type: "scatter", mode: "markers+text", cliponaxis: false,
          x: live.peaks.map((p) => p.frequency), y: live.peaks.map((p) => scale(p.level_db + o)),
          text: live.peaks.map((_, i) => String(i + 1)),
          textposition: live.peaks.map((p) => (near(p.frequency) ? "top right" : "top center")),
          textfont: { ...theme.reading, color: theme.ink },
          marker: { symbol: "triangle-down", size: 8, color: theme.ink, standoff: 3 },
        });
      }
      for (const [name, f] of placed) {
        shapes.push({ type: "line", yref: "paper", x0: f, x1: f, y0: 0, y1: 1, line: { color: theme.ink, width: 1 } });
        notes.push({ yref: "paper", y: 1, yanchor: "top", x: f, xanchor: name === "a" ? "right" : "left", text: name.toUpperCase(), showarrow: false, font: { ...theme.reading, color: theme.chassis }, bgcolor: theme.ink, borderpad: 2 });
      }
      traces.push({
        type: "scatter", mode: "markers", x: placed.map(([, f]) => f), y: placed.map(([, f]) => scale(cursorLevel(live, f)! + o)),
        marker: { symbol: "diamond", size: 9, color: theme.screen, line: { color: theme.ink, width: 1.5 } },
      });
      notes.push({ xref: "paper", yref: "paper", x: 1, xanchor: "left", xshift: 6, y: 0, yanchor: "middle", text: axis.unit, showarrow: false, font: theme.title });
    }
    const linearTop = live ? roundUp(1.05 * scale(live.levelDb.reduce((m, v) => Math.max(m, v), -Infinity) + offset(live))) : 1;
    const power = 3 * Math.floor(Math.log10(linearTop) / 3);
    const steps = ticks(0, linearTop, 5);
    const title = linear
      ? `${quantity === "density" ? "Density (1/Hz" : "Power (relative"}${power ? `, ×10<sup>${String(power).replace("-", "−")}</sup>` : ""})`
      : quantity === "density" ? "Density (dB/Hz)" : "Power (dB)";
    return [traces, {
      margin: { ...MARGIN, t: TOP, b: BOTTOM }, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, showlegend: false,
      hovermode: false, dragmode: "zoom", font: theme.reading, shapes, annotations: notes, uirevision: "fixed",
      xaxis: { ...theme.axis, range: live ? [live.low, live.high] : [0, 1], ...(live ? axis.axis : { showticklabels: false }), uirevision: `${live?.low}|${live?.high}` },
      yaxis: {
        ...theme.axis, fixedrange: true, title: { text: title, font: theme.title, standoff: 6 },
        ...(linear
          ? { range: [0, linearTop], tickmode: "array", tickvals: steps, ticktext: steps.map((v) => String(+(v / 10 ** power).toPrecision(3))) }
          : { range: [refDb - DIVISIONS * dbPerDiv, refDb], tick0: refDb, dtick: dbPerDiv }),
      },
    }];
  }, [theme, live, held, quantity, linear, refDb, dbPerDiv, show, cursors]);

  const on = useMemo(
    () => ({
      plotly_relayout: (e: Record<string, number>) => {
        const [low, high] = [e["xaxis.range[0]"], e["xaxis.range[1]"]];
        if (low !== undefined && high !== undefined) setRange(low, high);
      },
    }),
    [setRange],
  );

  const place = (e: React.MouseEvent<HTMLElement>) => {
    const area = e.currentTarget.getBoundingClientRect();
    const width = area.width - MARGIN.l - MARGIN.r;
    return { at: (e.clientX - area.left - MARGIN.l) / width, width };
  };

  /**
   * A press that does not move places a cursor; two at the same place show the full span.
   * Read from the pointer itself: Plotly reports the last hovered point, and its double-click ignores distance.
   */
  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    const { live: t, cursors } = useAnalyzer.getState();
    const { at, width } = place(e);
    if (!t || e.button !== 0 || at < 0 || at > 1) return;
    const [x, y, which] = [e.clientX, e.clientY, e.shiftKey ? "b" : "a"] as const;
    const last = press.current;
    const second = e.timeStamp - last.time < 350 && Math.hypot(x - last.x, y - last.y) < 5;
    press.current = { time: second ? -Infinity : e.timeStamp, x, y, cursors: second ? last.cursors : cursors };
    const up = (end: PointerEvent) => {
      if (Math.hypot(end.clientX - x, end.clientY - y) > 4) return;
      if (second) {
        useAnalyzer.setState({ cursors: last.cursors }); // the first click moved one
        return fullSpan();
      }
      const perPixel = (t.high - t.low) / width;
      setCursor(which, strongestNear(t, t.low + at * (t.high - t.low), 5 * perPixel));
    };
    window.addEventListener("pointerup", up, { once: true });
  };

  /** Wheel: zoom around the pointer. With Shift, or sideways: pan. */
  const onWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    const t = useAnalyzer.getState().live;
    if (!t || performance.now() - wheel.current < 60) return;
    wheel.current = performance.now();
    const at = Math.min(Math.max(place(e).at, 0), 1);
    const span = t.high - t.low;
    const step = e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY) ? Math.sign(e.deltaX || e.deltaY) * span * 0.1 : 0;
    if (step) return setRange(t.low + step, t.high + step);
    const next = span * (e.deltaY > 0 ? 1.25 : 0.8);
    const low = t.low + at * span - at * next;
    setRange(low, low + next);
  };

  const under = live && pointer !== null ? live.low + pointer * (live.high - live.low) : null;
  const level = live && under !== null ? levelAt(live, under) : null;

  return (
    <div className="relative min-h-0 flex-1" onWheel={onWheel} onPointerDownCapture={onPointerDown}
      onPointerMove={(e) => { const { at } = place(e); setPointer(at >= 0 && at <= 1 ? at : null); }}
      onPointerLeave={() => setPointer(null)}>
      <Plot name="spectrum" className="size-full" data={data} layout={layout} on={on as never}
        label={live ? `Spectrum from ${si(live.low, "Hz")} to ${si(live.high, "Hz")}` : "Spectrum, no measurement yet"} />
      {live && pointer !== null && level !== null && (
        <>
          <span aria-hidden className="pointer-events-none absolute w-px bg-ink-3"
            style={{ top: TOP, bottom: BOTTOM, left: `calc(${MARGIN.l}px + (100% - ${MARGIN.l + MARGIN.r}px) * ${pointer})` }} />
          <output className="reading pointer-events-none absolute border border-line bg-raised px-1.5 text-ink"
            style={{ top: TOP + 6, right: MARGIN.r + 6 }}>
            {si(under!, "Hz", live.bin_width)}, {decibel(level + offsetDb(quantity, live.enbw_hz), 2)} {quantity === "density" ? "dB/Hz" : "dB"}
          </output>
        </>
      )}
    </div>
  );
}
