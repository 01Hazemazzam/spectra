import { useMemo } from "react";
import { useAnalyzer, WATERFALL_ROWS } from "../../stores/analyzer";
import { Plot } from "../../visualizations/Plot";
import { MARGIN, ticksOf, usePlotTheme } from "../../visualizations/theme";
import { useHeat } from "./useHeat";

export function WaterfallPlot() {
  const theme = usePlotTheme();
  const w = useAnalyzer((s) => s.waterfall);
  const [low, high] = useHeat();

  const [data, layout] = useMemo(() => {
    const step = w ? (w.high - w.low) / w.rows[0]!.length : 1;
    const total = (w?.rowSeconds ?? 1) * WATERFALL_ROWS;
    const frequency = ticksOf(w?.low ?? 0, w?.high ?? 1, "Hz");
    const time = ticksOf(0, total, "s", 4);
    const data = w
      ? [{
          type: "heatmap", z: w.rows, x0: w.low + step / 2, dx: step, y0: w.rowSeconds / 2, dy: w.rowSeconds,
          zmin: low, zmax: high, zauto: false, colorscale: theme.heat, zsmooth: false, showscale: false,
          hovertemplate: "%{x:.6~s}Hz, %{y:.4~s}s ago<br>Power %{z:.1f} dB<extra></extra>",
        }]
      : [];
    return [data, {
      // The part without data yet has the colour of the chassis, not of low power.
      margin: { ...MARGIN, t: 8, b: 40 }, paper_bgcolor: "transparent", plot_bgcolor: theme.chassis, hoverlabel: theme.hover,
      font: theme.reading, dragmode: false,
      xaxis: {
        ...theme.axis, showgrid: false, range: w ? [w.low, w.high] : [0, 1], fixedrange: true, ...(w ? frequency.axis : { showticklabels: false }),
        title: { text: `Frequency (${frequency.unit})`, font: theme.title, standoff: 4 },
      },
      yaxis: {
        ...theme.axis, showgrid: false, range: [total, 0], fixedrange: true, ...(w ? time.axis : { showticklabels: false }),
        title: { text: `Time ago (${time.unit})`, font: theme.title, standoff: 6 },
      },
    }];
  }, [theme, w, low, high]);

  return <Plot name="waterfall" className="size-full" data={data} layout={layout} label="Waterfall: power against frequency and time, newest at the top" />;
}
