import { useState } from "react";
import { Button, Section, Segmented, Toggle } from "../../components/controls";
import { Num, Pick } from "../../components/fields";
import { LabPage, plotOf, ReadingStrip, tableOf } from "../../components/LabPage";
import { runLab } from "../../services/labs";
import { WINDOWS } from "../../services/schemes";
import { si } from "../../services/units";
import { createLab } from "../../stores/lab";
import type { LinesView, PointsView } from "../../types/lab";
import { LinePlot } from "../../visualizations/LinePlot";
import { PlanePlot } from "../../visualizations/PlanePlot";

type Method = "window" | "butterworth" | "chebyshev1" | "chebyshev2" | "elliptic";
type Response = "lowpass" | "highpass" | "bandpass" | "bandstop" | "notch";
type Spec = {
  fs: number; response: Response; method: Method; f1: number; f2: number; order: number; num_taps: number; window: string; beta: number;
  ripple_db: number; attenuation_db: number; q: number;
  test: boolean; zero_phase: boolean; tones: [number, number]; noise: number;
};
type Result = {
  magnitude: LinesView; phase: LinesView; delay: LinesView; impulse: LinesView; step: LinesView; roots: PointsView; time?: LinesView; spectrum?: LinesView;
  readings: { stable: boolean; max_pole_radius: number; edges_3db: number[]; length: number | null; sections: number | null };
};

const METHODS = [
  { value: "window", label: "FIR, window method" }, { value: "butterworth", label: "IIR, Butterworth" }, { value: "chebyshev1", label: "IIR, Chebyshev I" },
  { value: "chebyshev2", label: "IIR, Chebyshev II" }, { value: "elliptic", label: "IIR, elliptic" },
] as const;
const RESPONSES = [
  { value: "lowpass", label: "Low-pass" }, { value: "highpass", label: "High-pass" }, { value: "bandpass", label: "Band-pass" },
  { value: "bandstop", label: "Band-stop" }, { value: "notch", label: "Notch" },
] as const;
const two = (r: Response) => r === "bandpass" || r === "bandstop";

const useFilter = createLab<Spec, Result>(
  "filter",
  {
    fs: 48_000, response: "lowpass", method: "elliptic", f1: 4000, f2: 8000, order: 6, num_taps: 101, window: "hamming", beta: 8.6,
    ripple_db: 1, attenuation_db: 60, q: 30, test: false, zero_phase: false, tones: [1000, 9000], noise: 0.01,
  },
  ({ test, zero_phase, tones, noise, f2, ...filter }) => ({
    filter: { ...filter, f2: two(filter.response) ? f2 : null }, zero_phase,
    signal: test ? { fs: filter.fs, duration: 8192 / filter.fs, components: [...tones.map((frequency) => ({ kind: "sine", frequency })), { kind: "noise", power: noise }] } : null,
  }),
);

export function FilterPage() {
  const { spec, result, ranges, change } = useFilter();
  const [angle, setAngle] = useState<"phase" | "delay">("phase");
  const [answer, setAnswer] = useState<"impulse" | "step">("impulse");
  const r = result?.readings;
  const fir = spec.method === "window";
  const plot = (name: keyof Result & string) => plotOf(useFilter, name, ranges);

  return (
    <LabPage lab={useFilter} fs={spec.fs}
      readings={r && (
        <ReadingStrip items={[
          ["Stable", r.stable ? "Yes" : "No", "All poles inside the unit circle"],
          !fir && ["Largest pole radius", r.max_pole_radius.toFixed(6)],
          r.length !== null && ["Coefficients", String(r.length)],
          r.sections !== null && ["Second-order sections", String(r.sections), "The filter runs as a chain of these, which keeps rounding errors small"],
          ...r.edges_3db.map((f, i): [string, string, string] => [r.edges_3db.length > 1 ? `−3 dB edge ${i + 1}` : "−3 dB edge", si(f, "Hz"), "Relative to the largest gain"]),
        ]} />
      )}
      settings={
        <>
          <Section title="Design">
            <Pick label="Response" value={spec.response} options={RESPONSES} onChange={(response) => change({ response })} />
            <Pick label="Method" value={spec.method} options={METHODS} onChange={(method) => change({ method })} />
            <Num label="Sampling rate" value={spec.fs} unit="Hz" min={1} max={1e10} onChange={(fs) => change({ fs })} />
            <Num label={spec.response === "notch" ? "Centre" : two(spec.response) ? "Lower edge" : "Cutoff"} value={spec.f1} unit="Hz" min={1e-3} onChange={(f1) => change({ f1 })} />
            {two(spec.response) && <Num label="Upper edge" value={spec.f2} unit="Hz" min={1e-3} onChange={(f2) => change({ f2 })} />}
            {spec.response === "notch" && !fir && <Num label="Quality" value={spec.q} min={0.1} max={10_000} step={1} onChange={(q) => change({ q })} />}
            {fir ? (
              <>
                <Num label="Length" value={spec.num_taps} min={3} max={20_001} step={2} onChange={(v) => change({ num_taps: Math.round(v) })} />
                <Pick label="Window" value={spec.window} options={WINDOWS} onChange={(window) => change({ window })} />
                {spec.window === "kaiser" && <Num label="Kaiser beta" value={spec.beta} min={0} max={30} step={0.5} onChange={(beta) => change({ beta })} />}
              </>
            ) : spec.response !== "notch" && (
              <>
                <Num label="Order" value={spec.order} min={1} max={24} whole onChange={(order) => change({ order })} />
                {(spec.method === "chebyshev1" || spec.method === "elliptic") && <Num label="Ripple" value={spec.ripple_db} unit="dB" min={0.001} max={20} step={0.1} onChange={(ripple_db) => change({ ripple_db })} />}
                {(spec.method === "chebyshev2" || spec.method === "elliptic") && <Num label="Attenuation" value={spec.attenuation_db} unit="dB" min={1} max={200} step={5} onChange={(attenuation_db) => change({ attenuation_db })} />}
              </>
            )}
          </Section>
          {spec.response !== "notch" && <Order spec={spec} use={(n) => change(fir ? { num_taps: n } : { order: n })} />}
          <Section title="Test signal">
            <Toggle label="Filter a test signal" checked={spec.test} onChange={(test) => change({ test })} />
            {spec.test && (
              <>
                <Num label="Tone 1" value={spec.tones[0]} unit="Hz" min={0} onChange={(v) => change({ tones: [v, spec.tones[1]] })} />
                <Num label="Tone 2" value={spec.tones[1]} unit="Hz" min={0} onChange={(v) => change({ tones: [spec.tones[0], v] })} />
                <Num label="Noise power" value={spec.noise} min={0} max={1000} onChange={(noise) => change({ noise })} />
                <Toggle label="Zero phase (forward and backward)" checked={spec.zero_phase} onChange={(zero_phase) => change({ zero_phase })} />
              </>
            )}
          </Section>
        </>
      }>
      {result && (
        <div className="grid h-full grid-cols-[3fr_2fr] grid-rows-2 gap-px bg-line">
          <LinePlot title="Magnitude" view={result.magnitude} {...plot("magnitude")} depth={fir ? 120 : spec.attenuation_db + 40} />
          {result.spectrum
            ? <LinePlot title="Test signal, spectrum" view={result.spectrum} {...plot("spectrum")} />
            : <PlanePlot name="roots" title="Zeros and poles" view={result.roots} circle axes={["Real part", "Imaginary part"]} table={tableOf(useFilter, "roots")} />}
          <LinePlot title={angle === "phase" ? "Phase" : "Group delay"} view={result[angle]} {...plot(angle)}
            tabs={<Segmented label="Curve" value={angle} onChange={setAngle} options={[{ value: "phase", label: "Phase" }, { value: "delay", label: "Group delay" }]} />} />
          {result.time
            ? <LinePlot title="Test signal, waveform" view={result.time} {...plot("time")} />
            : <LinePlot title={answer === "impulse" ? "Impulse response" : "Step response"} view={result[answer]} {...plot(answer)}
                tabs={<Segmented label="Response to" value={answer} onChange={setAnswer} options={[{ value: "impulse", label: "Impulse response" }, { value: "step", label: "Step response" }]} />} />}
        </div>
      )}
    </LabPage>
  );
}

/** From a tolerance scheme to the smallest design that meets it. */
function Order({ spec, use }: { spec: Spec; use: (order: number) => void }) {
  const [room, setRoom] = useState(1000);
  const [note, setNote] = useState<string | null>(null);
  const edges = two(spec.response) ? [spec.f1, spec.f2] : [spec.f1];
  const sign = spec.response === "lowpass" || spec.response === "bandstop" ? 1 : -1;
  const stopband = edges.map((f, i) => f + (i ? -sign : sign) * room);
  const find = async () => {
    const { fs, method, ripple_db, attenuation_db } = spec;
    try {
      const { order } = await runLab<{ order: number }>("filter-order", { method, fs, passband: edges, stopband, ripple_db, attenuation_db });
      const length = order % 2 || method !== "window" ? order : order + 1;
      if (method !== "window" && order > 24) return setNote(`This needs order ${order}; the limit is 24. Use a wider transition or another method.`);
      setNote(null);
      use(length);
    } catch (e) {
      setNote((e as Error).message);
    }
  };
  return (
    <Section title="Smallest order">
      <Num label="Transition" value={room} unit="Hz" min={0.001} onChange={setRoom} />
      {spec.method !== "elliptic" && spec.method !== "chebyshev1" && <Num label="Ripple" value={spec.ripple_db} unit="dB" min={0.001} max={20} step={0.1} onChange={(ripple_db) => useFilter.getState().change({ ripple_db })} />}
      {spec.method !== "elliptic" && spec.method !== "chebyshev2" && <Num label="Attenuation" value={spec.attenuation_db} unit="dB" min={1} max={200} step={5} onChange={(attenuation_db) => useFilter.getState().change({ attenuation_db })} />}
      <div className="mt-1.5 flex items-center justify-between gap-2">
        <span className="text-ink-3">Stop band from {stopband.map((f) => si(f, "Hz")).join(" and ")}</span>
        <Button onClick={() => void find()}>Find</Button>
      </div>
      {note && <p role="alert" className="mt-1 text-critical">{note}</p>}
    </Section>
  );
}
