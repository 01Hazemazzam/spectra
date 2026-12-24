import { type KeyboardEvent, type MouseEvent, useMemo, useRef, useState, type WheelEvent } from "react";
import type { Range } from "../types/lab";

export type Window = { x: Range; y: Range };
type Margin = { l: number; r: number; t: number; b: number };

/** One axis of a zoom around a point that keeps its place on the screen. */
export function around([low, high]: Range, at: number, factor: number): Range {
  const from = low + at * (high - low) * (1 - factor);
  return [from, from + (high - low) * factor];
}

/**
 * Zoom and pan in both directions for plots whose points are all on the screen side. Same handling
 * as in the line plots: drag, wheel, Shift and wheel, double-click, + − arrows Home.
 */
export function useZoom(all: Window, margin: Margin) {
  const [chosen, setChosen] = useState<Window | null>(null);
  const view = chosen ?? all;
  const [ax, bx, ay, by] = [...view.x, ...view.y];
  const wheel = useRef(0);
  const by2 = (px: number, py: number, factor: number) => setChosen({ x: around(view.x, px, factor), y: around(view.y, py, factor) });
  const pan = (dx: number, dy: number) => {
    const move = ([a, b]: Range, share: number): Range => [a + share * (b - a), b + share * (b - a)];
    setChosen({ x: move(view.x, dx), y: move(view.y, dy) });
  };
  const place = (e: MouseEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const share = (v: number) => Math.min(Math.max(v, 0), 1);
    return [share((e.clientX - r.left - margin.l) / (r.width - margin.l - margin.r)), share(1 - (e.clientY - r.top - margin.t) / (r.height - margin.t - margin.b))] as const;
  };
  const latest = useRef(view);
  latest.current = view;
  const on = useMemo(() => ({
    plotly_relayout: (e: Record<string, number>) => {
      const range = (axis: "x" | "y"): Range => {
        const [a, b] = [e[`${axis}axis.range[0]`], e[`${axis}axis.range[1]`]];
        return a === undefined || b === undefined ? latest.current[axis] : [a, b];
      };
      if (Object.keys(e).some((k) => k.includes("axis.range["))) setChosen({ x: range("x"), y: range("y") });
    },
  }), []);
  return {
    view: useMemo<Window>(() => ({ x: [ax, bx], y: [ay, by] }), [ax, bx, ay, by]),
    on: on as unknown as Record<string, (event: never) => void>,
    handlers: {
      onDoubleClick: () => setChosen(null),
      onWheel: (e: WheelEvent<HTMLElement>) => {
        if (performance.now() - wheel.current < 60) return;
        wheel.current = performance.now();
        if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return pan(0.1 * Math.sign(e.deltaX || e.deltaY), 0);
        by2(...place(e), e.deltaY > 0 ? 1.25 : 0.8);
      },
      onKeyDown: (e: KeyboardEvent) => {
        const action = {
          "+": () => by2(0.5, 0.5, 0.5), "=": () => by2(0.5, 0.5, 0.5), "-": () => by2(0.5, 0.5, 2), Home: () => setChosen(null),
          ArrowLeft: () => pan(-0.2, 0), ArrowRight: () => pan(0.2, 0), ArrowUp: () => pan(0, 0.2), ArrowDown: () => pan(0, -0.2),
        }[e.key];
        if (!action) return;
        e.preventDefault();
        action();
      },
    },
  };
}
