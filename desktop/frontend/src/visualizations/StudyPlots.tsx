import { useMemo, useState } from "react";
import { Segmented, Select } from "../components/controls";
import { small } from "../components/fields";
import { schemeName } from "../services/schemes";
import type { LinesView } from "../types/lab";
import type { CaseResult, ClassifierResult, ConvergenceResult, Count, RatePoint, RocPoint, StudyKind } from "../types/study";
import type { Axis, Curve } from "./curves";
import { CurvePlot } from "./CurvePlot";
import { heightOf } from "./lines";
import { LinePlot } from "./LinePlot";
import { Panel } from "./Panel";
import { Plot } from "./Plot";
import { usePlotTheme } from "./theme";

type Shown = (CaseResult & { label: string })[];
const EBN0: Axis = { name: "Eb/N0", unit: "dB" };
const BER: Axis = { name: "Bit error rate", log: true };
const SER: Axis = { name: "Symbol error rate", log: true };
const MISSED: Axis = { name: "Frames with errors", unit: "%", range: [0, 104] };
const EVM: Axis = { name: "EVM, RMS", unit: "%" };
const PFA: Axis = { name: "False-alarm probability", log: true };
const PD: Axis = { name: "Detection probability", within: [0, 1.02] };
const PFA_SET: Axis = { name: "False-alarm probability, set", log: true };
const PFA_MEASURED: Axis = { name: "False-alarm probability, measured", log: true };
const ESN0: Axis = { name: "Es/N0", unit: "dB" };
const CORRECT: Axis = { name: "Correct decisions", unit: "%", range: [0, 104] };

const n = (v: number) => v.toLocaleString("en-US");
const counted = (c: Count, what: string) => `${c.errors ? small(c.rate!) : "none"}: ${n(c.errors)} ${what} ${n(c.total)}<br>95 %: ${small(c.low)} to ${small(c.high)}`;

function rates(cases: Shown, key: "ber" | "ser"): Curve[] {
  return cases.map(({ label, result }) => {
    const points = (result as { points: RatePoint[] }).points;
    const theory = points.map((p) => ({ x: p.ebn0_db, y: p[`${key}_theory`] ?? null }));
    return {
      name: label,
      points: points.map((p) => ({ x: p.ebn0_db, y: p[key].rate, low: p[key].low, high: p[key].high, text: `${label}, ${p.ebn0_db} dB<br>${counted(p[key], "errors in")}` })),
      theory: theory.every((t) => t.y !== null) ? (theory as { x: number; y: number }[]) : undefined,
    };
  });
}
const evm = (cases: Shown): Curve[] => cases.map(({ label, result }) => ({
  name: label,
  points: (result as { points: RatePoint[] }).points.map((p) => ({ x: p.ebn0_db, y: p.evm === null ? null : 100 * p.evm, text: `${label}, ${p.ebn0_db} dB<br>EVM ${((p.evm ?? 0) * 100).toFixed(2)} %` })),
}));
const frames = (cases: Shown): Curve[] => cases.map(({ label, result }) => ({
  name: label,
  points: (result as { points: RatePoint[] }).points.map((p) => ({
    x: p.ebn0_db, y: (100 * (p.frame_errors ?? 0)) / (p.frames || 1), text: `${label}, ${p.ebn0_db} dB<br>${p.frame_errors} of ${p.frames} frames with errors, ${p.missed} not found`,
  })),
}));
const roc = (cases: Shown, alarms: boolean): Curve[] => cases.map(({ label, result }) => {
  const points = [...(result as { points: RocPoint[] }).points].sort((a, b) => a.pfa_nominal - b.pfa_nominal);
  return alarms
    ? { name: label, theory: points.map((p) => ({ x: p.pfa_nominal, y: p.pfa_nominal })),
        points: points.map((p) => ({ x: p.pfa_nominal, y: p.pfa.rate, low: p.pfa.low, high: p.pfa.high, text: `${label}, set to ${small(p.pfa_nominal)}<br>${counted(p.pfa, "alarms in")}` })) }
    : { name: label, theory: points.map((p) => ({ x: p.pfa_nominal, y: p.pd_theory })),
        points: points.map((p) => ({ x: p.pfa.rate ?? 0, y: p.pd.rate, low: p.pd.low, high: p.pd.high, text: `${label}<br>False alarms ${small(p.pfa.rate ?? 0)}<br>Detected ${counted(p.pd, "of")}` })).filter((p) => p.x > 0) };
});
const accuracy = (cases: Shown): Curve[] => cases.map(({ label, result }) => ({
  name: label, points: (result as ClassifierResult).accuracy_by_esn0.map(([x, y]) => ({ x, y: 100 * y, text: `${label}, ${x} dB<br>${(100 * y).toFixed(1)} % correct` })),
}));

const TABS: Record<Exclude<StudyKind, "convergence">, Record<string, string>> = {
  ber: { ber: "BER", ser: "SER", evm: "EVM" },
  link: { ber: "BER", ser: "SER", evm: "EVM", frames: "Frames" },
  roc: { roc: "ROC", alarms: "False alarms" },
  classifier: { accuracy: "Accuracy", confusion: "Confusion", features: "Features" },
};

/** Which case a plot shows, for plots that have room for one only. */
function CaseChoice({ cases, selected, onSelect }: { cases: Shown; selected: number; onSelect?: ((index: number) => void) | undefined }) {
  if (cases.length < 2 || !onSelect) return cases.length > 1 && <span className="text-ink">{cases[selected]!.label}</span>;
  const options = cases.map((c, i) => ({ value: String(i), label: c.label }));
  const set = { label: "Case shown", value: String(selected), options, onChange: (v: string) => onSelect(+v) };
  return cases.map((c) => c.label).join("").length < 40 ? <span className="shrink-0"><Segmented {...set} /></span> : <span className="w-52"><Select {...set} /></span>;
}

/** The plots of a study, for a running one, a finished one or several stored ones side by side. */
export function StudyPlots({ kind, cases, selected: wanted = 0, onSelect }: { kind: StudyKind; cases: Shown; selected?: number; onSelect?: ((index: number) => void) | undefined }) {
  const selected = Math.min(wanted, cases.length - 1);
  const [tab, setTab] = useState("");
  const offered = useMemo(() => {
    if (kind === "convergence") return {};
    if (kind !== "ber") return TABS[kind];
    // FSK has no error vector, and with fading its average does not exist.
    const points = cases.flatMap(({ result }) => (result as { points: RatePoint[] }).points);
    const { evm: _, ...rates } = TABS.ber;
    return points.length > 0 && points.every((p) => p.evm === null) ? rates : TABS.ber;
  }, [cases, kind]);
  const shown = tab in offered ? tab : (Object.keys(offered)[0] ?? "");
  const curves = useMemo(() => {
    if (kind === "convergence") return [];
    if (shown === "ber" || shown === "ser") return rates(cases, shown);
    if (shown === "evm") return evm(cases);
    if (shown === "frames") return frames(cases);
    if (shown === "roc" || shown === "alarms") return roc(cases, shown === "alarms");
    return accuracy(cases);
  }, [cases, shown, kind]);
  if (kind === "convergence") return <Learning cases={cases} selected={selected} onSelect={onSelect} />;

  const tabs = <Segmented label="Plot" value={shown} onChange={setTab} options={Object.entries(offered).map(([value, label]) => ({ value, label }))} />;
  const theory = kind === "link" ? "Dashed: theory for noise alone" : "Dashed: theory";
  const plot = (title: string, x: Axis, y: Axis, note?: string, joined = false) => (
    <CurvePlot key={shown} name={shown} title={title} curves={curves} x={x} y={y} tabs={tabs} note={note} joined={joined} />
  );
  switch (shown) {
    case "ber": return plot("Bit error rate", EBN0, BER, theory, kind === "link");
    case "ser": return plot("Symbol error rate", EBN0, SER, curves.some((c) => c.theory) ? theory : undefined, kind === "link");
    case "evm": return plot("Error vector magnitude", EBN0, EVM);
    case "frames": return plot("Frames with errors", EBN0, MISSED);
    case "roc": return plot("Receiver operating characteristic", PFA, PD, theory);
    case "alarms": return plot("False alarms, measured against set", PFA_SET, PFA_MEASURED, "Dashed: exactly as set");
    case "accuracy": return plot("Classifier accuracy", ESN0, CORRECT);
  }
  const one = cases[selected]!;
  const choice = <CaseChoice cases={cases} selected={selected} onSelect={onSelect} />;
  return shown === "confusion" ? <Confusion tabs={tabs} choice={choice} label={one.label} result={one.result as ClassifierResult} /> : <Features tabs={tabs} choice={choice} label={one.label} result={one.result as ClassifierResult} />;
}

const LEARNING = { error: "Excess error", weights: "Weight error" };
function learningView(result: ConvergenceResult, tab: keyof typeof LEARNING): LinesView {
  const x = Float64Array.from(tab === "error" ? result.sample : result.history_sample);
  return {
    type: "lines", shape: "line", points: x.length, x_range: [x[0]!, x[x.length - 1]!], x_name: "Sample", x_unit: "", y_name: LEARNING[tab], y_unit: "dB",
    series: result.curves.map((c) => ({ name: c.label, x, y: Float32Array.from((tab === "error" ? c.excess_mse_db : c.misalignment_db).map((v) => v ?? NaN)) })),
  };
}

function Learning({ cases, selected, onSelect }: { cases: Shown; selected: number; onSelect?: ((index: number) => void) | undefined }) {
  const [tab, setTab] = useState<keyof typeof LEARNING>("weights");
  const [range, setRange] = useState<[number, number] | null>(null);
  const one = cases[selected]!;
  const views = useMemo(() => cases.map((c) => learningView(c.result as ConvergenceResult, tab)), [cases, tab]);
  const view = views[selected]!;
  // One scale for all cases, so that switching shows the difference.
  const height = useMemo((): [number, number] => {
    const each = views.map((v) => heightOf(v, [-Infinity, Infinity]));
    return [Math.min(...each.map((h) => h[0])), Math.max(...each.map((h) => h[1]))];
  }, [views]);
  const table = async () => new Blob([[["sample", ...view.series.map((s) => `"${s.name} (dB)"`)].join(","), ...Array.from(view.series[0]!.x, (x, i) => [x, ...view.series.map((s) => s.y[i])].join(","))].join("\n") + "\n"], { type: "text/csv" });
  return (
    <LinePlot name={`learning-${tab}`} title={`${LEARNING[tab]}, ${one.label}`} view={view} range={range ?? undefined} onZoom={setRange} table={table} height={height} {...(cases.length === 1 && { note: `Mean of ${n((one.result as ConvergenceResult).runs)} runs` })}
      choice={<CaseChoice cases={cases} selected={selected} onSelect={onSelect} />}
      tabs={<Segmented label="Plot" value={tab} onChange={setTab} options={Object.entries(LEARNING).map(([value, label]) => ({ value: value as keyof typeof LEARNING, label }))} />} />
  );
}

function Confusion({ tabs, choice, label, result }: { tabs: React.ReactNode; choice: React.ReactNode; label: string; result: ClassifierResult }) {
  const theme = usePlotTheme();
  const names = result.schemes.map(schemeName);
  const [data, layout] = useMemo(() => {
    const share = result.confusion.map((row) => { const all = row.reduce((a, b) => a + b, 0) || 1; return row.map((v) => (100 * v) / all); });
    const axis = { ...theme.axis, showgrid: false, type: "category", fixedrange: true };
    return [[{
      type: "heatmap", x: names, y: names, z: share, zmin: 0, zmax: 100, colorscale: theme.heat, showscale: false, xgap: 2, ygap: 2,
      text: share.map((row) => row.map((v) => (v === 0 ? "" : v < 1 ? "<1" : v.toFixed(0)))), texttemplate: "%{text}", textfont: { size: 12, family: theme.reading.family },
      hovertext: result.confusion.map((row, i) => row.map((v, j) => `Sent ${names[i]}, decided ${names[j]}<br>${v} signals, ${share[i]![j]!.toFixed(1)} %`)), hoverinfo: "text", hoverlabel: theme.hover,
    }], {
      margin: { l: 78, r: 20, t: 10, b: 48 }, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, font: theme.reading, dragmode: false,
      xaxis: { ...axis, title: { text: "Decision", font: theme.title, standoff: 8 } }, yaxis: { ...axis, autorange: "reversed", title: { text: "Sent", font: theme.title, standoff: 8 } },
    }];
  }, [result, theme, names.join()]);
  const table = async () => new Blob([["sent", ...names].join(",") + "\n" + result.confusion.map((row, i) => [names[i], ...row].join(",")).join("\n") + "\n"], { type: "text/csv" });
  return (
    <Panel name="confusion" title={`Confusion, ${label}`} tabs={tabs} choice={choice} legend={[]} note={`Percent of the signals sent, ${n(result.test_signals)} test signals`} table={table}>
      <Plot name="confusion" className="absolute inset-0" data={data} layout={layout} label={`Confusion table of ${label}`} />
    </Panel>
  );
}

const FEATURES: Record<string, string> = {
  envelope_std: "Envelope spread", envelope_m4: "Envelope, 4th moment", envelope_m6: "Envelope, 6th moment", line_1: "Carrier line", line_2: "Line of the square", line_4: "Line of the 4th power",
  line_8: "Line of the 8th power", raw_envelope_cv: "Envelope before the filter", frequency_std: "Frequency spread", frequency_kurtosis: "Frequency kurtosis",
};
function Features({ tabs, choice, label, result }: { tabs: React.ReactNode; choice: React.ReactNode; label: string; result: ClassifierResult }) {
  const theme = usePlotTheme();
  const rows = useMemo(() => Object.entries(result.feature_importance).sort((a, b) => a[1] - b[1]), [result]);
  const [data, layout] = useMemo(() => [[{
    type: "bar", orientation: "h", x: rows.map((r) => 100 * r[1]), y: rows.map((r) => FEATURES[r[0]] ?? r[0]), width: 0.5, marker: { color: theme.traces[0] },
    text: rows.map((r) => `${(100 * r[1]).toFixed(1)} %`), textposition: "outside", cliponaxis: false, textfont: { ...theme.reading, color: theme.ink }, hoverinfo: "skip",
  }], {
    margin: { l: 178, r: 56, t: 10, b: 44 }, paper_bgcolor: "transparent", plot_bgcolor: theme.screen, font: theme.reading, dragmode: false,
    xaxis: { ...theme.axis, fixedrange: true, rangemode: "tozero", title: { text: "Share in the decisions (%)", font: theme.title, standoff: 6 } }, yaxis: { ...theme.axis, fixedrange: true, showgrid: false, tickfont: theme.title },
  }] as const, [rows, theme]);
  const table = async () => new Blob([`feature,importance\n${rows.map((r) => r.join(",")).join("\n")}\n`], { type: "text/csv" });
  return (
    <Panel name="features" title={`Features, ${label}`} tabs={tabs} choice={choice} legend={[]} table={table}>
      <Plot name="features" className="absolute inset-0" data={data as unknown as object[]} layout={layout} label={`Importance of the features for ${label}`} />
    </Panel>
  );
}
