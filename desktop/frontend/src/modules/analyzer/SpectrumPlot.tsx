import { useMemo, useRef } from "react";
import { decibel, si, ticks } from "../../services/units";
import { levelAt, offsetDb, strongestNear, type Trace, useAnalyzer } from "../../stores/analyzer";
import { Plot } from "../../visualizations/Plot";
import { frequencyTicks, MARGIN, usePlotTheme } from "../../visualizations/theme";

const DIVISIONS = 10;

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

  const [data, layout] = useMemo(() => {
    const offset = (t: Trace) => offsetDb(quantity, t.enbw_hz);
    const scale = (db: number) => (linear ? 10 ** (db / 10) : db);
    const unit = quantity === "density" ? (linear ? "1/Hz" : "dB/Hz") : linear ? "" : "dB";
    const line = (t: Trace, i: number, name: string) => ({
      type: "scatter", mode: "lines", name, x: t.x, y: t.levelDb.map((v) => scale(v + offset(t))),
      line: { color: theme.traces[i], width: i === 0 ? 1.25 : 1 },
      hovertemplate: `${name}: %{y:${linear ? ".3e" : ".2f"}} ${unit}<extra></extra>`,
    });
    const traces: object[] = held.map((t, i) => line(t, i + 1, `Trace ${i + 2}, held`));
    const shapes: object[] = [];
    const notes: object[] = [];
    if (live) {
      traces.push(line(live, 0, "Trace 1"));
      const o = offset(live);
      if (show.noise && live.noise_psd_db !== null) {
        const floor = scale(live.noise_psd_db + 10 * Math.log10(live.enbw_hz) + o);
        shapes.push({ type: "line", xref: "paper", x0: 0, x1: 1, y0: floor, y1: floor, line: { color: theme.ink3, width: 1, dash: "dash" } });
        notes.push({ xref: "paper", x: 1, xanchor: "right", y: floor, yanchor: "bottom", text: "Noise floor", showarrow: false, font: { ...theme.title, color: theme.ink2 }, bgcolor: theme.screen, borderpad: 1 });
      }
      if (show.occupied && live.occupied) {
        const { low, high } = live.occupied;
        shapes.push({ type: "rect", yref: "paper", x0: low, x1: high, y0: 0, y1: 1, layer: "below", line: { width: 0 }, fillcolor: theme.ink, opacity: 0.07 });
        notes.push({ yref: "paper", y: 1, yanchor: "top", x: (low + high) / 2, text: "Occupied band", showarrow: false, font: { ...theme.title, color: theme.ink2 } });
      }
      if (show.peaks)
        traces.push({
          type: "scatter", mode: "markers+text", hoverinfo: "skip", cliponaxis: false,
          x: live.peaks.map((p) => p.frequency), y: live.peaks.map((p) => scale(p.level_db + o)),
          text: live.peaks.map((_, i) => String(i + 1)), textposition: "top center",
          textfont: { ...theme.reading, color: theme.ink },
          marker: { symbol: "triangle-down", size: 8, color: theme.ink, standoff: 3 },
        });
      for (const [name, f] of Object.entries(cursors)) {
        if (f === null) continue;
        const level = levelAt(live, f);
        shapes.push({ type: "line", yref: "paper", x0: f, x1: f, y0: 0, y1: 1, line: { color: theme.ink, width: 1, dash: "dot" } });
        notes.push({ yref: "paper", y: name === "a" ? 0 : 0.08, yanchor: "bottom", x: f, xanchor: "left", text: ` ${name.toUpperCase()}${level === null ? "" : ` ${decibel(level + o)} ${quantity === "density" ? "dB/Hz" : "dB"}`}`, showarrow: false, font: { ...theme.reading, color: theme.ink } });
      }
    }
    const top = refDb;
    const bottom = refDb - DIVISIONS * dbPerDiv;
    const linearTop = live ? roundUp(1.05 * scale(live.levelDb.reduce((m, v) => Math.max(m, v), -Infinity) + offset(live))) : 1;
    const power = 3 * Math.floor(Math.log10(linearTop) / 3);
    const steps = ticks(0, linearTop, 5);
    return [traces, {
      margin: { ...MARGIN, t: 8, b: 24 }, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, showlegend: false,
      hovermode: "x", hoverdistance: 30, hoverlabel: theme.hover, dragmode: "zoom", font: theme.reading,
      shapes, annotations: notes, uirevision: "fixed",
      xaxis: { ...theme.axis, range: live ? [live.low, live.high] : [0, 1], ...(live && frequencyTicks(live.low, live.high)), hoverformat: ".7~s", ticksuffix: "Hz", uirevision: `${live?.low}|${live?.high}` },
      yaxis: {
        ...theme.axis, fixedrange: true,
        ...(linear ? { range: [0, linearTop], tickmode: "array", tickvals: steps, ticktext: steps.map((v) => String(+(v / 10 ** power).toPrecision(3))) } : { range: [bottom, top], tick0: top, dtick: dbPerDiv }),
        title: { text: linear
          ? `${quantity === "density" ? "Density (1/Hz" : "Power (relative"}${power ? `, ×10<sup>${String(power).replace("-", "−")}</sup>` : ""})`
          : quantity === "density" ? "Density (dB/Hz)" : "Power (dB)", font: theme.title, standoff: 6 },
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

  /**
   * A press that does not move places a cursor; two at the same place show the full span.
   * Read from the pointer itself: Plotly reports the last hovered point, and its double-click ignores distance.
   */
  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    const { live: t, cursors } = useAnalyzer.getState();
    const area = e.currentTarget.getBoundingClientRect();
    const width = area.width - MARGIN.l - MARGIN.r;
    const at = (e.clientX - area.left - MARGIN.l) / width;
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
    const area = e.currentTarget.getBoundingClientRect();
    const at = Math.min(Math.max((e.clientX - area.left - MARGIN.l) / (area.width - MARGIN.l - MARGIN.r), 0), 1);
    const span = t.high - t.low;
    const step = e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY) ? Math.sign(e.deltaX || e.deltaY) * span * 0.1 : 0;
    if (step) return setRange(t.low + step, t.high + step);
    const next = span * (e.deltaY > 0 ? 1.25 : 0.8);
    const low = t.low + at * span - at * next;
    setRange(low, low + next);
  };

  return (
    <div className="min-h-0 flex-1" onWheel={onWheel} onPointerDownCapture={onPointerDown}>
      <Plot className="size-full" data={data} layout={layout} on={on as never}
        label={live ? `Spectrum from ${si(live.low, "Hz")} to ${si(live.high, "Hz")}` : "Spectrum, no measurement yet"} />
    </div>
  );
}
