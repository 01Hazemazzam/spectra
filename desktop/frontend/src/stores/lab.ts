import { create, type StoreApi, type UseBoundStore } from "zustand";
import { EngineOffline } from "../services/engine";
import { runLab } from "../services/labs";
import type { LinesView, Range } from "../types/lab";
import { useApp } from "./app";

export type Lab<S extends object, R extends object> = {
  spec: S;
  result: R | null;
  /** Visible part of the x axis per plot; missing means all. */
  ranges: Record<string, Range>;
  /** What the user chose; null means all, even where the page would open with a part. */
  zooms: Record<string, Range | null>;
  busy: boolean;
  error: string | null;
  ms: number;
  change: (patch: Partial<S>) => void;
  replace: (spec: S) => void;
  zoom: (plot: string, range: Range | null) => void;
  refresh: () => void;
};
export type LabStore<S extends object, R extends object> = UseBoundStore<StoreApi<Lab<S, R>>> & { lab: string; initial: S; sent: (spec: S) => object };

/**
 * One workspace: its settings and the last result. Every change is computed at once. Only one
 * request is on its way at a time; changes made meanwhile are computed right after.
 * `sent` turns the settings on the screen into the engine's specification. `opening` gives the part
 * of a long record that is worth seeing first; a zoom by the user replaces it.
 */
export function createLab<S extends object, R extends object>(lab: string, initial: S, sent: (spec: S) => object = (s) => s,
  opening: (spec: S) => Record<string, Range> = () => ({})): LabStore<S, R> {
  let running = false;
  let again = false;

  const store = create<Lab<S, R>>((set, get) => {
    async function compute(): Promise<void> {
      if (running) {
        again = true;
        return;
      }
      running = true;
      set({ busy: true });
      const began = performance.now();
      try {
        const { spec, zooms } = get();
        const ranges = parts({ ...opening(spec), ...zooms });
        const result = await runLab<R>(lab, sent(spec), ranges);
        const kept = still(ranges, result);
        // A zoom outside the new data showed nothing: ask again without it.
        if (Object.keys(kept).length < Object.keys(ranges).length) {
          again = true;
          set({ zooms: Object.fromEntries(Object.entries(ranges).map(([k, v]) => [k, kept[k] ? v : null])) });
        } else set({ result, error: null, ms: performance.now() - began, ranges });
      } catch (e) {
        if (e instanceof EngineOffline) useApp.getState().engineLost();
        set({ error: e instanceof Error ? e.message : String(e) });
      } finally {
        running = false;
      }
      if (again) {
        again = false;
        void compute();
      } else set({ busy: false });
    }
    return {
      spec: initial, result: null, ranges: {}, zooms: {}, busy: false, error: null, ms: 0,
      change: (patch) => { useApp.setState({ experiment: null }); set({ spec: { ...get().spec, ...patch } }); void compute(); },
      replace: (spec) => { set({ spec, zooms: {} }); void compute(); },
      zoom: (plot, range) => {
        set({ zooms: { ...get().zooms, [plot]: range } });
        void compute();
      },
      refresh: () => void compute(),
    };
  });
  return Object.assign(store, { lab, initial, sent });
}

const parts = (zooms: Record<string, Range | null>) =>
  Object.fromEntries(Object.entries(zooms).filter((z): z is [string, Range] => z[1] !== null));

/** Drop a zoom that lies outside the new data, for example after a change of the sampling rate. */
function still(ranges: Record<string, Range>, result: object): Record<string, Range> {
  return Object.fromEntries(
    Object.entries(ranges).filter(([plot, [low, high]]) => {
      const all = ((result as Record<string, unknown>)[plot] as LinesView | undefined)?.x_range;
      return !all || (all[0] < high && all[1] > low); // a plot that is not there now may come back
    }),
  );
}
