declare module "plotly.js-cartesian-dist-min" {
  export type PlotElement = HTMLDivElement & {
    on: (event: string, handler: (data: never) => void) => void;
    removeAllListeners: (event: string) => void;
  };
  const Plotly: {
    react: (el: HTMLElement, data: object[], layout: object, config?: object) => Promise<PlotElement>;
    relayout: (el: HTMLElement, change: object) => Promise<PlotElement>;
    purge: (el: HTMLElement) => void;
    downloadImage: (figure: HTMLElement | { data: object[]; layout: object }, options: object) => Promise<string>;
    Plots: { resize: (el: HTMLElement) => void };
  };
  export default Plotly;
}
