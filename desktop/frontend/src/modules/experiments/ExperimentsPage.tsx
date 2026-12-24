import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CaseTable, duration } from "../../components/CaseTable";
import { Button, TextField, Toggle } from "../../components/controls";
import { saveFile } from "../../services/desktop";
import { changeExperiment, deleteExperiment, exportExperiment, importExperiment, listExperiments, readExperiment } from "../../services/experiments";
import { openExperiment } from "../../services/open";
import { isStudy, kindName, MAX_CASES } from "../../services/studies";
import { useApp } from "../../stores/app";
import type { CaseResult, ExperimentOverview, ExperimentRecord } from "../../types/study";
import { StudyPlots } from "../../visualizations/StudyPlots";
import { WORKSPACES } from "../registry";

type Entry = Extract<ExperimentOverview, { name: string }>;
export const kindOf = (kind: string): string => (isStudy(kind) ? kindName(kind) : (WORKSPACES.find((w) => `lab/${w.id}` === kind)?.name ?? "Laboratory"));
export const dateOf = (iso: string): string => new Date(iso).toLocaleString("sv-SE", { dateStyle: "short", timeStyle: "short" });
const say = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Stored experiments: look at one, or put several of the same kind side by side. */
export function ExperimentsPage() {
  const ready = useApp((s) => s.engineState === "ready");
  const [list, setList] = useState<ExperimentOverview[] | null>(null);
  const [marked, setMarked] = useState<string[]>([]);
  const [records, setRecords] = useState<Record<string, ExperimentRecord>>({});
  const [message, setMessage] = useState<{ text: string; bad?: boolean } | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const report = (e: unknown) => setMessage({ text: say(e), bad: true });

  const refresh = useCallback(async () => {
    try {
      const found = await listExperiments();
      setList(found);
      setMarked((m) => m.filter((id) => found.some((e) => e.id === id)));
    } catch (e) {
      report(e);
    }
  }, []);
  useEffect(() => { if (ready) void refresh(); }, [ready, refresh]);
  useEffect(() => {
    for (const id of marked) if (!records[id]) readExperiment(id).then((r) => setRecords((all) => ({ ...all, [id]: r })), report);
  }, [marked, records]);
  const count = list?.length ?? 0;
  const state = !ready ? "Waiting for the engine" : list ? `${count} ${count === 1 ? "experiment" : "experiments"}` : "Reading";
  useEffect(() => useApp.setState({ activity: { state, fs: null } }), [state]);

  const entries = (list ?? []).filter((e): e is Entry => !e.problem);
  const first = entries.find((e) => e.id === marked[0]);
  const toggle = (e: Entry, on: boolean) => setMarked(on ? [...marked, e.id] : marked.filter((id) => id !== e.id));
  const take = async (chosen: File | undefined) => {
    if (!chosen) return;
    try {
      const added = await importExperiment(chosen);
      setMessage({ text: `“${added.name}” was imported.` });
      await refresh();
      setMarked([added.id]);
    } catch (e) {
      report(e);
    }
  };

  return (
    <div className="grid h-full min-h-0 grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
      <section aria-label="Stored experiments" className="flex min-h-0 flex-col border-r border-line bg-chassis">
        <div className="flex h-10 shrink-0 items-center gap-3 border-b border-line px-3">
          <h2 className="font-semibold text-ink">Stored experiments</h2>
          <span className="ml-auto"><Button onClick={() => file.current?.click()} title="A JSON file that SPECTRA exported">Import</Button></span>
          <input ref={file} type="file" accept=".json,application/json" className="hidden" aria-label="Experiment file" onChange={(e) => { void take(e.target.files?.[0]); e.target.value = ""; }} />
        </div>
        {message && <p role="status" className={`border-b border-line px-3 py-1.5 ${message.bad ? "text-critical" : "text-ink-2"}`}>{message.text}</p>}
        {entries.length > 1 && (
          <p className="border-b border-line px-3 py-1.5 text-ink-2">
            {!first || !isStudy(first.kind) ? "Mark finished studies of one kind to compare them." : `Marked: ${kindOf(first.kind)}. Only studies of this kind can be added.`}
          </p>
        )}
        <ul className="min-h-0 flex-1 overflow-y-auto">
          {list?.map((e) => e.problem !== undefined ? (
            <li key={e.id} className="border-b border-line/60 px-3 py-2 text-critical">{e.id}: {e.problem}</li>
          ) : (
            <li key={e.id} className={`flex items-start gap-2 border-b border-line/60 px-3 py-1.5 ${marked.includes(e.id) ? "bg-raised" : ""}`}>
              <input type="checkbox" className="mt-1 size-3.5 accent-ink" aria-label={`Compare ${e.name}`} checked={marked.includes(e.id)}
                disabled={!!first && !marked.includes(e.id) && (marked.length >= MAX_CASES || !isStudy(e.kind) || e.kind !== first.kind || !e.finished)}
                title={first && e.kind !== first.kind ? "Only experiments of the same kind can be compared" : "Mark to compare"} onChange={(x) => toggle(e, x.target.checked)} />
              <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setMarked([e.id])}>
                <span className="flex justify-between gap-3"><span className="truncate font-semibold text-ink">{e.name}</span><span className="reading shrink-0 text-ink-2">{dateOf(e.created)}</span></span>
                <span className="flex justify-between gap-3 text-ink-2"><span className="truncate" title={e.cases.map((c) => c.label).join(", ")}>{kindOf(e.kind)}{isStudy(e.kind) && `: ${e.cases.map((c) => c.label).join(", ")}`}</span>
                  <span className="shrink-0">{!e.finished ? "Not run yet" : isStudy(e.kind) ? duration(e.seconds) : ""}</span></span>
              </button>
            </li>
          ))}
          {list?.length === 0 && (
            <li className="px-3 py-4 text-ink-2">
              Nothing stored yet. Run a study in the Performance Laboratory, or set up any laboratory, and press Save there.
              <div className="mt-2"><Button onClick={() => useApp.getState().open("performance")}>Open the Performance Laboratory</Button></div>
            </li>
          )}
        </ul>
      </section>
      {marked.length === 0 ? <div className="grid place-items-center bg-screen text-ink-2">{count > 0 && "Choose an experiment. Mark several of one kind to compare them."}</div>
        : marked.length === 1 ? records[marked[0]!] && <Details key={marked[0]} record={records[marked[0]!]!} report={report}
            onChanged={(r) => { setRecords({ ...records, [r.id]: r }); void refresh(); }}
            onDeleted={() => { setMarked([]); setMessage({ text: "Moved to the folder “Deleted” in the data folder." }); void refresh(); }} />
        : marked.every((id) => records[id]) && <Comparison key={marked.join()} records={marked.map((id) => records[id]!)} />}
    </div>
  );
}

const shown = (r: ExperimentRecord, prefix = ""): (CaseResult & { label: string })[] =>
  r.cases.filter((c) => c.result).map((c) => ({ label: prefix + c.label, result: c.result as never, summary: c.summary, seconds: c.seconds ?? 0 }));

/** Which cases to show first: some of every experiment. */
function firstChoice(sizes: number[]): string[] {
  const out: string[] = [];
  for (let c = 0; c < Math.max(...sizes); c++) sizes.forEach((n, r) => { if (c < n && out.length < MAX_CASES) out.push(`${r}/${c}`); });
  return out;
}

/** What all cases of an experiment have in common: modulation, receiver parts and channel. */
function circumstances(r: ExperimentRecord): string {
  const parts = r.cases.map((c) => [...c.algorithm.split(", "), ...c.channel.split(", ")]);
  return parts[0]!.filter((p) => parts.every((other) => other.includes(p))).join(", ");
}

function Comparison({ records }: { records: ExperimentRecord[] }) {
  const [selected, setSelected] = useState(0);
  const [chosen, setChosen] = useState(() => firstChoice(records.map((r) => r.cases.length)));
  const cases = useMemo(() => records.flatMap((r, i) => shown(r, `${i + 1}: `).filter((_, k) => chosen.includes(`${i}/${k}`))), [records, chosen]);
  const kind = records[0]?.kind;
  if (!kind || !isStudy(kind)) return null;
  return (
    <div className="flex min-h-0 min-w-0 flex-col bg-screen">
      <fieldset className="min-w-0 shrink-0 border-b border-line bg-chassis px-3 py-1.5">
        <legend className="sr-only">Cases to compare, up to {MAX_CASES}</legend>
        {records.map((r, i) => (
          <div key={r.id} className="flex flex-wrap items-center gap-x-4">
            <span className="flex w-full min-w-0 gap-2 pt-0.5 whitespace-nowrap text-ink-2"><span>{i + 1}: <span className="text-ink">{r.name}</span></span><span className="truncate" title={circumstances(r)}>{circumstances(r)}</span></span>
            {r.cases.map((c, k) => {
              const id = `${i}/${k}`;
              const on = chosen.includes(id);
              return <Toggle key={id} label={c.label} checked={on} disabled={on ? chosen.length === 1 : chosen.length >= MAX_CASES}
                onChange={(want) => { setSelected(0); setChosen(want ? [...chosen, id] : chosen.filter((x) => x !== id)); }} />;
            })}
          </div>
        ))}
      </fieldset>
      <div className="grid min-h-0 flex-1"><StudyPlots kind={kind} cases={cases} selected={Math.min(selected, cases.length - 1)} onSelect={setSelected} /></div>
      <CaseTable cases={cases} colored={kind !== "convergence"} selected={selected} onSelect={setSelected} />
    </div>
  );
}

function Details({ record, report, onChanged, onDeleted }: { record: ExperimentRecord; report: (e: unknown) => void; onChanged: (r: ExperimentRecord) => void; onDeleted: () => void }) {
  const [selected, setSelected] = useState(0);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const cases = useMemo(() => shown(record), [record]);
  const study = isStudy(record.kind);
  const change = (patch: { name?: string; notes?: string }) => {
    const next = { name: patch.name ?? record.name, notes: patch.notes ?? record.notes };
    changeExperiment(record.id, next).then(() => onChanged({ ...record, ...next }), report);
  };
  const save = async (part: "record.json" | "table.csv" | "report.pdf") => {
    setBusy(true);
    try {
      const name = record.name.replace(/[^\p{L}\p{N} _-]+/gu, "").trim().replace(/\s+/g, "-") || record.id;
      await saveFile(`${name}.${part.split(".")[1]}`, await exportExperiment(record.id, part));
    } catch (e) {
      report(e);
    } finally {
      setBusy(false);
    }
  };
  const facts: [string, string][] = [
    ["Number", record.id], ["Made", dateOf(record.created)], ["SPECTRA", `${record.conditions.spectra}, NumPy ${record.conditions.numpy}, SciPy ${record.conditions.scipy}`],
    ["Computer", `${record.conditions.system}${record.conditions.workers ? `, ${record.conditions.workers} workers` : ""}${record.imported ? " (imported)" : ""}`],
  ];
  return (
    <div className="flex min-h-0 min-w-0 flex-col bg-screen">
      <div className="flex h-10 shrink-0 items-center gap-2 border-b border-line bg-chassis px-3">
        <div className="w-72"><TextField label="Name of the experiment" value={record.name} onChange={(name) => change({ name })} /></div>
        <Button onClick={() => openExperiment(record)} title="Load the settings, and the results of a study">Open</Button>
        <span className="ml-auto flex gap-1">
          <Button disabled={busy || !record.cases.every((c) => c.result)} onClick={() => void save("report.pdf")} title="Method, settings, figures, comparison and limits">{busy ? "Working" : "PDF report"}</Button>
          <Button disabled={busy || !record.cases.every((c) => c.result)} onClick={() => void save("table.csv")} title="Every measured value of every case">Results CSV</Button>
          <Button disabled={busy} onClick={() => void save("record.json")} title="The whole experiment. SPECTRA can import it again">JSON</Button>
          <Button onClick={() => setAsking(true)}>Delete</Button>
        </span>
      </div>
      {asking && (
        <div role="alertdialog" aria-label="Delete this experiment?" className="flex items-center gap-3 border-b border-line bg-raised px-3 py-1.5 text-ink">
          Delete “{record.name}”? The file moves to the folder “Deleted”.
          <span className="ml-auto flex gap-1"><Button onClick={() => { deleteExperiment(record.id).then(onDeleted, report); }}>Delete</Button><Button onClick={() => setAsking(false)}>Keep</Button></span>
        </div>
      )}
      <div className="min-h-0 flex-1 overflow-y-auto">
        {study && cases.length > 0 && <div className="grid h-[52%] min-h-72 border-b border-line"><StudyPlots kind={record.kind as never} cases={cases} selected={selected} onSelect={setSelected} /></div>}
        {study && cases.length > 0 && <CaseTable cases={cases} colored={record.kind !== "convergence"} selected={selected} onSelect={setSelected} />}
        <div className="grid grid-cols-2 gap-x-8 gap-y-3 border-t border-line bg-chassis px-3 py-3">
          <dl className="grid h-fit grid-cols-[72px_1fr] gap-x-3 gap-y-0.5">{facts.map(([k, v]) => <div key={k} className="contents"><dt className="text-ink-2">{k}</dt><dd className="text-ink select-text">{v}</dd></div>)}</dl>
          <label className="block text-ink-2">Notes
            <textarea key={record.notes} defaultValue={record.notes} rows={3} maxLength={5000} className="mt-1 block w-full resize-y rounded-control border border-line bg-raised px-1.5 py-1 text-ink select-text"
              onBlur={(e) => { if (e.target.value !== record.notes) change({ notes: e.target.value }); }} />
          </label>
          <table className="col-span-2 w-full border-collapse text-left">
            <thead><tr>{["Case", "Algorithm", "Channel", "Seed"].map((h) => <th key={h} scope="col" className="border-b border-line py-1 pr-4 font-medium text-ink-2">{h}</th>)}</tr></thead>
            <tbody>{record.cases.map((c) => <tr key={c.label} className="align-top">{[c.label, c.algorithm, c.channel || "none", c.seed || "none"].map((v, i) => <td key={i} className="border-b border-line/60 py-1 pr-4 text-ink">{v}</td>)}</tr>)}</tbody>
          </table>
          {!study && <Readings result={record.cases[0]!.result as Record<string, unknown>} />}
        </div>
      </div>
    </div>
  );
}

const readable = (v: unknown): string => (typeof v === "number" ? String(+v.toPrecision(6)).replace("-", "−") : typeof v === "boolean" ? (v ? "yes" : "no") : v === null ? "none" : typeof v === "string" ? v : JSON.stringify(v));

/** Stored numbers of a laboratory under the names they have in the file. */
function Readings({ result }: { result: Record<string, unknown> }) {
  const flat = Object.entries(result).flatMap(([k, v]) => (v && typeof v === "object" && !Array.isArray(v) ? Object.entries(v) : [[k, v] as [string, unknown]])).filter(([, v]) => !Array.isArray(v) || v.length < 5);
  return (
    <dl className="col-span-2 grid grid-cols-[repeat(auto-fill,minmax(260px,1fr))] gap-x-8">
      {flat.map(([k, v]) => <div key={k} className="flex justify-between gap-3 border-b border-line/60 py-0.5"><dt className="truncate text-ink-2">{k.replaceAll("_", " ")}</dt><dd className="reading truncate text-ink">{readable(v)}</dd></div>)}
    </dl>
  );
}
