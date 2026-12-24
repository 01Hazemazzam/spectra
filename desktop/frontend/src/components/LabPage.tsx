import { type ReactNode, useEffect } from "react";
import { labTable } from "../services/labs";
import { merge } from "../services/merge";
import type { LabStore } from "../stores/lab";
import { useApp } from "../stores/app";
import { WORKSPACES } from "../modules/registry";
import { SaveBox } from "./SaveBox";
import type { Range } from "../types/lab";

/** What a line plot needs from its workspace: the zoom and the table of all points. */
export function plotOf<S extends object, R extends object>(lab: LabStore<S, R>, plot: string, ranges: Record<string, Range>) {
  return {
    name: plot,
    range: ranges[plot],
    onZoom: (range: Range | null) => lab.getState().zoom(plot, range),
    table: tableOf(lab, plot),
  };
}
export const tableOf = <S extends object, R extends object>(lab: LabStore<S, R>, plot: string) => () =>
  labTable(lab.lab, lab.sent(lab.getState().spec), plot);

/** Plots on the screen, settings on the right, readings below: the same places as in the analyzer. */
export function LabPage<S extends object, R extends object>({ lab, fs, settings, readings, children }: {
  lab: LabStore<S, R>; fs: number | null; settings: ReactNode; readings?: ReactNode;
  /** Rendered once there is a result. */
  children: ReactNode;
}) {
  const { result, busy, error, ms, spec } = lab();
  const ready = useApp((s) => s.engineState === "ready");
  const pending = useApp((s) => s.pending);
  const name = useApp((s) => WORKSPACES.find((w) => w.id === s.workspace)?.name ?? "");
  useEffect(() => {
    const { result, error, refresh, replace } = lab.getState();
    if (!ready) return;
    if (pending?.lab === lab.lab) {
      useApp.setState({ pending: null });
      replace(merge(lab.initial, pending.screen));
    } else if (!result || error) refresh();
  }, [ready, lab, pending]);
  const state = error ? "Halted" : busy ? "Computing" : result ? `Computed in ${Math.round(ms)} ms` : "Waiting for the engine";
  useEffect(() => useApp.setState({ activity: { state, fs } }), [state, fs]);

  return (
    <div className="grid h-full min-h-0 grid-cols-[minmax(0,1fr)_272px]">
      <div className="flex min-h-0 min-w-0 flex-col bg-screen">
        {error && <p role="alert" className="border-b border-line bg-chassis px-3 py-1.5 text-critical">{error}</p>}
        {/* An old result stays visible while a setting is wrong, but dimmed: it no longer matches. */}
        <div className={`min-h-0 flex-1 ${error ? "opacity-40" : ""}`}>{result && children}</div>
        {result && readings && <div className={error ? "opacity-40" : ""}>{readings}</div>}
      </div>
      <aside aria-label="Settings" className="min-h-0 overflow-y-auto border-l border-line bg-chassis">
        {settings}
        <SaveBox suggestion={name} hint="Keeps settings, seed and readings." content={result && !error ? { lab: lab.lab, spec: lab.sent(spec), screen: spec } : null} />
      </aside>
    </div>
  );
}

export type Reading = [name: string, value: ReactNode, explanation?: string];

/** The strip below the plots. Empty values are left out by the caller, never shown as zero. */
export function ReadingStrip({ items }: { items: (Reading | null | false)[] }) {
  return (
    <dl className="grid grid-cols-[repeat(auto-fill,minmax(188px,1fr))] gap-x-5 border-t border-line bg-chassis px-3 py-2">
      {items.filter((i): i is Reading => !!i).map(([name, value, explanation], i) => (
        <div key={i} title={explanation} className="flex items-baseline justify-between gap-2 border-b border-line/60 py-0.5">
          <dt className="truncate text-ink-2">{name}</dt>
          <dd className="reading whitespace-nowrap text-ink">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
