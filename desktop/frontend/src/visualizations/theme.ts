import { useMemo } from "react";
import { tickLabels, ticks } from "../services/units";
import { useApp } from "../stores/app";

/** Plotly needs plain colours, so the CSS variables are read once per theme. */
export function usePlotTheme() {
  const theme = useApp((s) => s.theme);
  return useMemo(() => {
    const css = getComputedStyle(document.documentElement);
    const v = (name: string) => css.getPropertyValue(`--${name}`).trim();
    const reading = { family: '"B612", Consolas, sans-serif', size: 10.5, color: v("ink-2") };
    return {
      screen: v("screen"), grid: v("grid"), line: v("line"), ink: v("ink"), ink2: v("ink-2"), ink3: v("ink-3"),
      traces: [v("trace-1"), v("trace-2"), v("trace-3"), v("trace-4")],
      reading,
      title: { family: '"Barlow Semi Condensed", sans-serif', size: 12, color: v("ink-3") },
      axis: {
        gridcolor: v("grid"), linecolor: v("line"), zeroline: false, showline: true, mirror: true,
        ticks: "outside", ticklen: 4, tickcolor: v("line"), tickfont: reading,
      },
      hover: { bgcolor: v("raised"), bordercolor: v("line"), font: { ...reading, size: 11.5, color: v("ink") } },
      // One hue, dark to light: brighter always means stronger. On light paper the order is reversed.
      heat:
        theme === "dark"
          ? [[0, "#121416"], [0.18, "#241c0e"], [0.4, "#5c3f06"], [0.62, "#a26c00"], [0.8, "#dc9d2a"], [1, "#fff0cc"]]
          : [[0, "#fafaf8"], [0.18, "#f3e8d0"], [0.4, "#deb972"], [0.62, "#b07d13"], [0.8, "#7a5300"], [1, "#2e1f00"]],
    };
  }, [theme]);
}

/** Shared by the spectrum and the waterfall, so their frequency axes line up. */
export const MARGIN = { l: 58, r: 26 };

export function frequencyTicks(low: number, high: number) {
  const tickvals = ticks(low, high);
  return { tickmode: "array", tickvals, ticktext: tickLabels(tickvals, "Hz") };
}

/** The colour scale as a CSS gradient, for the legend. */
export const HEAT_CSS = {
  dark: "linear-gradient(90deg,#121416,#241c0e 18%,#5c3f06 40%,#a26c00 62%,#dc9d2a 80%,#fff0cc)",
  light: "linear-gradient(90deg,#fafaf8,#f3e8d0 18%,#deb972 40%,#b07d13 62%,#7a5300 80%,#2e1f00)",
};
