import { useEffect, useState } from "react";
import { CaseTable, duration } from "../../components/CaseTable";
import { Button, RunButton, Section, Select, TextField } from "../../components/controls";
import { Num, Pick } from "../../components/fields";
import { SaveBox } from "../../components/SaveBox";
import { listExamples, tryClassifier } from "../../services/experiments";
import { schemeName } from "../../services/schemes";
import { MAX_CASES, STUDIES } from "../../services/studies";
import { useApp } from "../../stores/app";
import { planText, useStudy } from "../../stores/study";
import type { Example, StudyKind } from "../../types/study";
import { StudyPlots } from "../../visualizations/StudyPlots";
import { CaseEditor, CommonEditor } from "./CaseEditor";

const KINDS = Object.entries(STUDIES).map(([value, s]) => ({ value: value as StudyKind, label: s.name }));

export function PerformancePage() {
  const study = useStudy();
  const { kind, plans, selected, busy, job, error, outcomes } = study;
  const ready = useApp((s) => s.engineState === "ready");
  const experiment = useApp((s) => s.experiment);
  const cases = plans[kind];
  const outcome = outcomes[kind];
  const running = busy && job?.kind === kind;
  const changed = !!outcome && !running && outcome.plan !== planText(kind, cases);
  const percent = Math.round((job?.fraction ?? 0) * 100);
  const state = running ? `Running, ${percent} %` : error ? "Halted" : outcome ? `Finished in ${duration(outcome.seconds)}` : ready ? "Ready" : "Waiting for the engine";
  const link = kind === "link" ? (cases[0]!.spec.link as { symbol_rate: number; receiver: { frame: { sps: number } } }) : null;
  const select = outcome && outcome.cases.length <= cases.length ? study.select : undefined;
  const more = MAX_CASES - cases.length;
  const fs = link && link.symbol_rate * link.receiver.frame.sps;
  useEffect(() => useApp.setState({ activity: { state, fs } }), [state, fs]);

  return (
    <div className="grid h-full min-h-0 grid-cols-[minmax(0,1fr)_272px]">
      <div className="flex min-h-0 min-w-0 flex-col bg-screen">
        <div className="flex h-10 shrink-0 items-center gap-3 border-b border-line bg-chassis px-3">
          <RunButton running={busy} disabled={!ready} onClick={() => (busy ? study.cancel() : void study.run())} />
          {busy && job ? (
            <>
              <progress aria-label="Progress" value={job.fraction} max={1} className="h-1.5 w-64" />
              <span className="reading text-ink">{percent} %</span>
              <span className="text-ink-2">{job.kind === kind ? duration(job.seconds) : `${STUDIES[job.kind].name} is running`}</span>
            </>
          ) : (
            <span className="text-ink-2">{changed ? "The settings changed after this result. Run again to update it." : outcome ? (experiment ? `Experiment “${experiment}”.` : "Not saved yet. Name it on the right and press Save.") : STUDIES[kind].about}</span>
          )}
        </div>
        {error && <p role="alert" className="border-b border-line bg-chassis px-3 py-1.5 text-critical">{error}</p>}
        <div className="grid min-h-0 flex-1">
          {outcome ? <StudyPlots kind={kind} cases={outcome.cases} selected={selected} onSelect={select} /> : (
            <div className="grid place-items-center text-center text-ink-2">
              {running ? <p>The first points appear in a moment.</p> : (
                <div className="flex flex-col items-center gap-3">
                  <RunButton running={false} disabled={!ready || busy} onClick={() => void study.run()} />
                  <p>Measures {cases.length === 1 ? "this case" : `these ${cases.length} cases`}: {cases.map((c) => c.label).join(", ")}.{more > 0 && <><br />To compare, you can add {more === 1 ? "1 more case" : `${more} more cases`} on the right.</>}</p>
                </div>
              )}
            </div>
          )}
        </div>
        {outcome && !running && <CaseTable cases={outcome.cases} colored={kind !== "convergence"} selected={selected} onSelect={select} />}
      </div>
      <aside aria-label="Settings" className="min-h-0 overflow-y-auto border-l border-line bg-chassis">
        <Section title="Study">
          <p className="mb-0.5 text-ink-2">Question</p>
          <Select label="Question" value={kind} options={KINDS} onChange={study.setKind} />
          <Examples />
        </Section>
        <SaveBox suggestion={study.title ?? (cases.length === 1 ? `${STUDIES[kind].name}: ${cases[0]!.label}` : `${STUDIES[kind].name}, ${cases.length} cases`)}
          content={!busy && outcome?.job ? { job: outcome.job } : null} hint={outcome?.job ? "Keeps settings, seed and results." : "Run the study, then save it here."} />
        <Section title="Cases" action={<Button disabled={busy || cases.length >= MAX_CASES} title="Copies the selected case" onClick={study.add}>Add</Button>}>
          <ul className="mb-2">
            {cases.map((c, i) => (
              <li key={i}>
                <button type="button" aria-pressed={i === selected} onClick={() => study.select(i)}
                  className={`flex h-6 w-full items-center gap-2 truncate rounded-control px-1.5 text-left ${i === selected ? "bg-ink text-chassis" : "text-ink-2 hover:text-ink"}`}>
                  {kind !== "convergence" && <span aria-hidden className="h-0.5 w-3.5 shrink-0" style={{ background: `var(--trace-${i + 1})` }} />}
                  <span className="truncate">{c.label}</span>
                </button>
              </li>
            ))}
          </ul>
          <fieldset disabled={busy} className="disabled:opacity-60">
            <div className="mb-1 grid grid-cols-[88px_1fr] items-center gap-2"><span className="text-ink-2">Name</span><TextField label="Name of the case" value={cases[selected]!.label} onChange={study.rename} /></div>
            <CaseEditor />
            {cases.length > 1 && <div className="mt-1 flex justify-end"><Button onClick={study.removeCase}>Remove case</Button></div>}
          </fieldset>
        </Section>
        {kind === "classifier" && outcome?.job && !busy && <TryClassifier labels={outcome.cases.map((c) => c.label)} selected={selected} schemes={cases[Math.min(selected, cases.length - 1)]!.spec.schemes as string[]} />}
        <fieldset disabled={busy} className="disabled:opacity-60"><CommonEditor /></fieldset>
      </aside>
    </div>
  );
}

function Examples() {
  const [examples, setExamples] = useState<Example[]>([]);
  const ready = useApp((s) => s.engineState === "ready");
  const busy = useStudy((s) => s.busy);
  useEffect(() => { if (ready) listExamples().then(setExamples, () => setExamples([])); }, [ready]);
  const [chosen, setChosen] = useState("");
  const pick = (id: string) => {
    setChosen(id);
    const e = examples.find((x) => x.id === id);
    if (e && !busy) { useStudy.getState().load(e.name, e.kind, e.cases); useApp.setState({ experiment: null }); }
  };
  const about = examples.find((e) => e.id === chosen)?.text;
  return (
    <>
      <p className="mt-1 mb-0.5 text-ink-2">Example</p>
      <Select label="Example" value={chosen} options={[{ value: "", label: "Choose…" }, ...examples.map((e) => ({ value: e.id, label: e.name }))]} onChange={pick} />
      {about && <p className="mt-1 text-ink-3">{about}</p>}
    </>
  );
}

/** Send one new signal to the classifier that was just trained. */
function TryClassifier({ labels, selected, schemes }: { labels: string[]; selected: number; schemes: string[] }) {
  const [trial, setTrial] = useState({ scheme: schemes[0]!, esn0_db: 10, seed: 1 });
  const [answer, setAnswer] = useState<{ votes: Record<string, number>; decision: string; sent: string } | null>(null);
  const [problem, setProblem] = useState("");
  const label = labels[Math.min(selected, labels.length - 1)]!;
  const send = async () => {
    try {
      setProblem("");
      setAnswer({ ...(await tryClassifier({ case: label, ...trial })), sent: trial.scheme });
      setTrial({ ...trial, seed: trial.seed + 1 });
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
    }
  };
  const votes = answer ? Object.entries(answer.votes).filter((v) => v[1] >= 0.01).sort((a, b) => b[1] - a[1]).slice(0, 4) : [];
  return (
    <Section title="Try it" action={<Button onClick={() => void send()}>Send a signal</Button>}>
      <Pick label="Sent" value={trial.scheme} options={schemes.map((value) => ({ value, label: schemeName(value) }))} onChange={(scheme) => setTrial({ ...trial, scheme })} />
      <Num label="Es/N0" value={trial.esn0_db} unit="dB" min={-30} max={60} step={1} onChange={(esn0_db) => setTrial({ ...trial, esn0_db })} />
      {problem && <p role="alert" className="text-critical">{problem}</p>}
      {answer && (
        <div aria-live="polite" className="mt-1">
          <p className="text-ink">Decision: {schemeName(answer.decision)}, {answer.decision === answer.sent ? "correct" : `wrong, ${schemeName(answer.sent)} was sent`}</p>
          {votes.map(([name, share]) => (
            <div key={name} className="grid grid-cols-[64px_1fr_44px] items-center gap-2 text-ink-2">
              <span>{schemeName(name)}</span><span className="h-1.5 bg-raised"><span className="block h-full bg-ink-2" style={{ width: `${100 * share}%` }} /></span><span className="reading text-right">{Math.round(100 * share)} %</span>
            </div>
          ))}
        </div>
      )}
    </Section>
  );
}
