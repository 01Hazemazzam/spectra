import Plotly, { type PlotElement } from "plotly.js-cartesian-dist-min";
import { useEffect, useRef } from "react";

type Figure = HTMLElement & { data: object[]; layout: object };

/** The plot with this name as a PNG at twice the screen resolution, on the screen's own background. */
export async function plotImage(name: string): Promise<Blob> {
  const el = document.querySelector<Figure>(`[data-plot="${name}"]`);
  if (!el) throw new Error("This plot is not on the screen.");
  const background = getComputedStyle(document.documentElement).getPropertyValue("--screen").trim();
  const { width, height } = el.getBoundingClientRect();
  const uri = await Plotly.toImage(
    { data: el.data, layout: { ...el.layout, paper_bgcolor: background } },
    { format: "png", width, height, scale: 2 },
  );
  const bytes = Uint8Array.from(atob(uri.slice(uri.indexOf(",") + 1)), (c) => c.charCodeAt(0));
  return new Blob([bytes], { type: "image/png" });
}

type Props = {
  name: string;
  data: object[];
  layout: object;
  label: string;
  on?: Record<string, (event: never) => void>;
  className?: string;
};

/** Thin wrapper: Plotly.react on every change, resize with the container, clean up at the end. */
export function Plot({ name, data, layout, label, on, className }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const handlers = useRef(on);
  handlers.current = on;

  useEffect(() => {
    const el = box.current!;
    let first = !el.classList.contains("js-plotly-plot");
    void Plotly.react(el, data, layout, {
      displayModeBar: false, showTips: false, doubleClick: false, responsive: false, scrollZoom: false,
    }).then((plot: PlotElement) => {
      if (!first) return;
      first = false;
      for (const name of Object.keys(handlers.current ?? {}))
        plot.on(name, (event) => handlers.current?.[name]?.(event));
    });
  }, [data, layout]);

  useEffect(() => {
    const el = box.current!;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => el.classList.contains("js-plotly-plot") && Plotly.Plots.resize(el));
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
      Plotly.purge(el);
      el.classList.remove("js-plotly-plot");
    };
  }, []);

  return <div ref={box} data-plot={name} role="img" aria-label={label} className={className} />;
}
