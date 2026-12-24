import { useMemo } from "react";
import { tickLabels, ticks } from "../../services/units";
import { offsetDb, useAnalyzer, WATERFALL_ROWS } from "../../stores/analyzer";
import { Plot } from "../../visualizations/Plot";
import { frequencyTicks, MARGIN, usePlotTheme } from "../../visualizations/theme";

export function WaterfallPlot() {
  const theme = usePlotTheme();
  const waterfall = useAnalyzer((s) => s.waterfall);
  const refDb = useAnalyzer((s) => s.refDb);
  const dbPerDiv = useAnalyzer((s) => s.dbPerDiv);
  const quantity = useAnalyzer((s) => s.quantity);
  const range = 10 * dbPerDiv;

  const [data, layout] = useMemo(() => {
    const w = waterfall;
    const columns = w?.rows[0]?.length ?? 1;
    const step = w ? (w.high - w.low) / columns : 1;
    const total = (w?.rowSeconds ?? 1) * WATERFALL_ROWS;
    const top = w ? refDb - offsetDb(quantity, w.enbwHz) : refDb; // rows hold levels, not densities
    const data = w
      ? [{
          type: "heatmap", z: w.rows, x0: w.low + step / 2, dx: step, y0: w.rowSeconds / 2, dy: w.rowSeconds,
          zmin: top - range, zmax: top, zauto: false, colorscale: theme.heat, zsmooth: false, showscale: false,
          hovertemplate: "%{x:.6~s}Hz, %{y:.4~s}s ago<br>Power %{z:.1f} dB<extra></extra>",
        }]
      : [];
    return [data, {
      margin: { ...MARGIN, t: 8, b: 38 }, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, hoverlabel: theme.hover,
      font: theme.reading, dragmode: false,
      xaxis: {
        ...theme.axis, showgrid: false, range: w ? [w.low, w.high] : [0, 1], fixedrange: true, ...(w && frequencyTicks(w.low, w.high)),
        title: { text: "Frequency (Hz)", font: theme.title, standoff: 4 },
      },
      yaxis: {
        ...theme.axis, showgrid: false, range: [total, 0], fixedrange: true, tickmode: "array",
        tickvals: ticks(0, total, 4), ticktext: tickLabels(ticks(0, total, 4), "s"),
        title: { text: "Time ago (s)", font: theme.title, standoff: 6 },
      },
    }];
  }, [theme, waterfall, refDb, range, quantity]);

  return <Plot className="size-full" data={data} layout={layout} label="Waterfall: level against frequency and time, newest at the top" />;
}
