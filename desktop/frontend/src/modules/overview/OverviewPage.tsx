import { type ReactNode, useEffect, useState } from "react";
import { Button } from "../../components/controls";
import { listExamples, listExperiments, readExperiment, readSettings } from "../../services/experiments";
import { openExperiment } from "../../services/open";
import { useApp } from "../../stores/app";
import { useStudy } from "../../stores/study";
import type { EngineSettings, Example, ExperimentOverview } from "../../types/study";
import { dateOf, kindOf } from "../experiments/ExperimentsPage";
import { WORKSPACES } from "../registry";
import { DEMOS } from "./demos";

const nameOf = (id: string) => WORKSPACES.find((w) => w.id === id)?.name ?? id;

function Row({ name, place, text, onOpen, disabled }: { name: string; place: string; text: ReactNode; onOpen: () => void; disabled?: boolean }) {
  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-x-4 border-b border-line/60 px-4 py-1.5">
      <p className="min-w-0"><span className="font-semibold text-ink">{name}</span><span className="ml-2 text-ink-3">{place}</span><br /><span className="text-ink-2">{text}</span></p>
      <Button onClick={onOpen} disabled={disabled ?? false} label={`Open ${name}`}>Open</Button>
    </li>
  );
}

/** Where to begin: things to try, what was stored last, and the state of this installation. */
export function OverviewPage() {
  const ready = useApp((s) => s.engineState === "ready");
  const engine = useApp((s) => s.engine);
  const open = useApp((s) => s.open);
  const busy = useStudy((s) => s.busy);
  const [examples, setExamples] = useState<Example[]>([]);
  const [recent, setRecent] = useState<ExperimentOverview[] | null>(null);
  const [settings, setSettings] = useState<EngineSettings | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    if (!ready) return;
    const fail = (e: unknown) => setProblem(e instanceof Error ? e.message : String(e));
    listExamples().then(setExamples, fail);
    listExperiments().then((all) => setRecent(all.slice(0, 6)), fail);
    readSettings().then(setSettings, fail);
  }, [ready]);
  const state = ready ? "Ready" : "Waiting for the engine";
  useEffect(() => useApp.setState({ activity: { state, fs: null } }), [state]);

  const heading = "px-4 pt-3 pb-1.5 font-semibold text-ink";
  return (
    <div className="grid h-full min-h-0 grid-cols-[minmax(0,1fr)_360px]">
      <section aria-labelledby="demos" className="min-h-0 overflow-y-auto bg-screen">
        <h2 id="demos" className={heading}>Ready to look at</h2>
        <ul className="border-t border-line/60">
          {DEMOS.map((d) => (
            <Row key={d.name} name={d.name} place={nameOf(d.lab)} text={d.text} disabled={!ready} onOpen={() => { useApp.setState({ pending: { lab: d.lab, screen: d.screen }, experiment: null }); open(d.lab); }} />
          ))}
        </ul>
        <h2 className={heading}>Studies: open one, then press Run</h2>
        <ul className="border-t border-line/60">
          {examples.map((e) => (
            <Row key={e.id} name={e.name} place={nameOf("performance")} text={e.text} disabled={busy} onOpen={() => { useStudy.getState().load(e.name, e.kind, e.cases); useApp.setState({ experiment: null }); open("performance"); }} />
          ))}
        </ul>
        {busy && <p className="px-4 py-2 text-ink-2">A study is running. Studies can be opened when it has finished.</p>}
      </section>
      <aside className="min-h-0 overflow-y-auto border-l border-line bg-chassis">
        {problem && <p role="alert" className="border-b border-line px-4 py-2 text-critical">{problem}</p>}
        <h2 className={heading}>Last experiments</h2>
        <ul>
          {recent?.map((e) => e.problem === undefined && (
            <li key={e.id}>
              <button type="button" className="w-full px-4 py-1 text-left hover:bg-raised" onClick={() => { readExperiment(e.id).then(openExperiment, (x) => setProblem(String(x))); }}>
                <span className="flex justify-between gap-3"><span className="truncate text-ink">{e.name}</span><span className="reading shrink-0 text-ink-3">{dateOf(e.created)}</span></span>
                <span className="text-ink-3">{kindOf(e.kind)}</span>
              </button>
            </li>
          ))}
          {recent?.length === 0 && <li className="px-4 py-1 text-ink-2">None yet. Every laboratory has a Save button at the bottom of its settings.</li>}
        </ul>
        <div className="mt-3 border-t border-line">
          <h2 className={heading}>This installation</h2>
          <dl className="grid grid-cols-[110px_1fr] gap-x-3 gap-y-1 px-4 pb-4">
            <dt className="text-ink-2">Version</dt><dd className="text-ink">{engine?.version ?? "unknown"}</dd>
            {settings && (
              <>
                <dt className="text-ink-2">Worker processes</dt><dd className="text-ink">{settings.workers_now} of {settings.processor_threads} threads</dd>
                <dt className="text-ink-2">Largest signal</dt><dd className="text-ink">{settings.max_samples.toLocaleString("en-US")} samples</dd>
                <dt className="text-ink-2">Data folder</dt><dd className="break-all text-ink select-text">{settings.folder}</dd>
              </>
            )}
          </dl>
          <div className="flex gap-1 px-4 pb-4"><Button onClick={() => open("settings")}>Settings and self-check</Button></div>
        </div>
      </aside>
    </div>
  );
}
