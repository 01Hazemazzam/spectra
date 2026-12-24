import { useState } from "react";
import { Section, Segmented } from "../../components/controls";
import { Num, OptionalNum, Pick } from "../../components/fields";
import { LabPage, plotOf, ReadingStrip } from "../../components/LabPage";
import { decibel, si } from "../../services/units";
import { createLab } from "../../stores/lab";
import type { LinesView } from "../../types/lab";
import { component } from "../../visualizations/lines";
import { LinePlot } from "../../visualizations/LinePlot";

type Task = "canceller" | "enhancer" | "notch" | "identification" | "excision" | "blanking";
type Algorithm = "lms" | "nlms" | "rls";
type Spec = {
  task: Task; fs: number; samples: number; wanted: "qpsk" | "tone" | "noise"; wanted_frequency: number; interference_db: number; interferer_frequency: number;
  drift_hz: number; noise_db: number | null; path_taps: number; filter: { algorithm: Algorithm; taps: number; mu: number; forgetting: number };
  delay: number; notch_bandwidth: number; notch_mu: number; threshold_db: number; segment: number; impulse_probability: number; blanking_factor: number; seed: number;
};
type Result = {
  time: LinesView; spectrum: LinesView; learning?: LinesView; weights?: LinesView; misalignment?: LinesView; tracking?: LinesView;
  readings: { sinr_before_db: number; sinr_after_db: number; improvement_db: number; too_short?: boolean; bins_cut?: number; bandwidth_cut?: number; samples_blanked?: number };
};
const TASKS: { value: Task; label: string; about: string }[] = [
  { value: "canceller", label: "Noise canceller", about: "A second input picks up the noise source. The filter learns its path and subtracts it." },
  { value: "enhancer", label: "Line enhancer", about: "One input only. The filter predicts the periodic part and splits it from the rest." },
  { value: "notch", label: "Adaptive notch", about: "A narrow notch follows one moving tone." },
  { value: "identification", label: "System identification", about: "The filter copies an unknown system from its input and output." },
  { value: "excision", label: "Narrowband excision", about: "Frequency bins that stand out are cut away, block by block." },
  { value: "blanking", label: "Impulse blanking", about: "Samples far above the usual level are set to zero." },
];
const LOWER = { learning: "Learning curve", weights: "Filter weights", misalignment: "Weight error", tracking: "Tracked frequency", time: "Waveform, in-phase part" } as const;
const SHORT: Record<keyof typeof LOWER, string> = { learning: "Learning", weights: "Weights", misalignment: "Weight error", tracking: "Tracking", time: "Waveform" };

const useAdaptive = createLab<Spec, Result>("adaptive", {
  task: "canceller", fs: 1e6, samples: 20_000, wanted: "qpsk", wanted_frequency: 50e3, interference_db: 10, interferer_frequency: 120e3, drift_hz: 0,
  noise_db: -30, path_taps: 8, filter: { algorithm: "nlms", taps: 16, mu: 0.05, forgetting: 0.999 }, delay: 16, notch_bandwidth: 2000, notch_mu: 0.01,
  threshold_db: 8, segment: 256, impulse_probability: 0.005, blanking_factor: 4, seed: 1,
}, undefined, (s) => ({ time: [(s.samples - 200) / s.fs, s.samples / s.fs] })); // the end, where the filter has settled

export function AdaptivePage() {
  const { spec, result, ranges, change } = useAdaptive();
  const [choice, setChoice] = useState<keyof typeof LOWER>("learning");
  const r = result?.readings;
  const { task, filter } = spec;
  const adapt = (patch: Partial<Spec["filter"]>) => change({ filter: { ...filter, ...patch } });
  const offered = (Object.keys(LOWER) as (keyof typeof LOWER)[]).filter((k) => result?.[k]);
  const shown = result?.[choice] ? choice : (offered[0] ?? "time");
  const learns = task === "canceller" || task === "enhancer" || task === "identification";
  const narrow = task === "enhancer" || task === "notch" || task === "excision";

  return (
    <LabPage lab={useAdaptive} fs={spec.fs}
      readings={r && (
        <ReadingStrip items={[
          ["SINR before", `${decibel(r.sinr_before_db, 2)} dB`, "Against the wanted signal, second half of the record"],
          ["SINR after", `${decibel(r.sinr_after_db, 2)} dB`, "Against the wanted signal, second half of the record"],
          ["Improvement", `${decibel(r.improvement_db, 2)} dB`],
          r.bandwidth_cut !== undefined && ["Band removed", si(r.bandwidth_cut, "Hz"), `${r.bins_cut} frequency bins`],
          r.samples_blanked !== undefined && ["Samples blanked", `${r.samples_blanked} of ${spec.samples.toLocaleString("en-US")}`],
          !!r.too_short && ["Filter length", "Too short", "The unknown path is longer than the filter, so it cannot be copied completely"],
        ]} />
      )}
      settings={
        <>
          <Section title="Task">
            <Pick label="Task" value={task} options={TASKS} onChange={(task) => change({ task })} />
            <p className="mt-1 text-ink-3">{TASKS.find((t) => t.value === task)!.about}</p>
          </Section>
          {learns && (
            <Section title="Adaptive filter">
              <div className="mb-1.5"><Segmented label="Algorithm" value={filter.algorithm} onChange={(algorithm) => adapt({ algorithm })}
                options={[{ value: "lms", label: "LMS" }, { value: "nlms", label: "NLMS" }, { value: "rls", label: "RLS" }]} /></div>
              <Num label="Length" value={filter.taps} unit="taps" min={1} max={512} whole onChange={(taps) => adapt({ taps })} />
              {filter.algorithm === "rls"
                ? <Num label="Forgetting" value={filter.forgetting} min={0.51} max={1} step={0.001} onChange={(forgetting) => adapt({ forgetting })} />
                : <Num label="Step size" value={filter.mu} min={1e-6} max={2} step={0.01} onChange={(mu) => adapt({ mu })} />}
              {task === "enhancer" && <Num label="Delay" value={spec.delay} unit="samples" min={1} max={10_000} whole onChange={(delay) => change({ delay })} />}
            </Section>
          )}
          {task === "notch" && (
            <Section title="Notch">
              <Num label="Bandwidth" value={spec.notch_bandwidth} unit="Hz" min={1} onChange={(notch_bandwidth) => change({ notch_bandwidth })} />
              <Num label="Step size" value={spec.notch_mu} min={1e-6} max={0.99} step={0.005} onChange={(notch_mu) => change({ notch_mu })} />
              <Num label="Tone drift" value={spec.drift_hz} unit="Hz" onChange={(drift_hz) => change({ drift_hz })} />
            </Section>
          )}
          {task === "excision" && (
            <Section title="Excision">
              <Num label="Threshold" value={spec.threshold_db} unit="dB" min={0.5} max={60} step={1} onChange={(threshold_db) => change({ threshold_db })} />
              <Num label="Segment" value={spec.segment} unit="samples" min={32} max={8192} whole onChange={(segment) => change({ segment })} />
            </Section>
          )}
          {task === "blanking" && (
            <Section title="Blanking">
              <Num label="Threshold" value={spec.blanking_factor} unit="× median" min={1.1} max={100} step={0.5} onChange={(blanking_factor) => change({ blanking_factor })} />
              <Num label="Impulse rate" value={spec.impulse_probability} min={1e-5} max={0.2} onChange={(impulse_probability) => change({ impulse_probability })} />
            </Section>
          )}
          <Section title="Input signal">
            {task !== "identification" && (
              <>
                <Pick label="Wanted" value={spec.wanted} options={[{ value: "qpsk", label: "QPSK" }, { value: "tone", label: "Tone" }, { value: "noise", label: "Noise" }]} onChange={(wanted) => change({ wanted })} />
                {spec.wanted === "tone" && <Num label="Frequency" value={spec.wanted_frequency} unit="Hz" onChange={(wanted_frequency) => change({ wanted_frequency })} />}
                <Num label="Interference" value={spec.interference_db} unit="dB" min={-60} max={80} step={1} onChange={(interference_db) => change({ interference_db })} />
              </>
            )}
            {narrow && <Num label="Interferer at" value={spec.interferer_frequency} unit="Hz" onChange={(interferer_frequency) => change({ interferer_frequency })} />}
            {(task === "canceller" || task === "identification") && <Num label="Path length" value={spec.path_taps} unit="taps" min={1} max={256} whole onChange={(path_taps) => change({ path_taps })} />}
            <OptionalNum toggle="Receiver noise" label="Noise" unit="dB" initial={-30} min={-150} max={60} step={1} value={spec.noise_db} onChange={(noise_db) => change({ noise_db })} />
            <Num label="Sampling rate" value={spec.fs} unit="Hz" min={1} max={1e10} onChange={(fs) => change({ fs })} />
            <Num label="Samples" value={spec.samples} min={1000} max={300_000} whole onChange={(samples) => change({ samples })} />
            <Num label="Random seed" value={spec.seed} min={0} max={4294967295} whole onChange={(seed) => change({ seed })} />
          </Section>
        </>
      }>
      {result && (
        <div className="grid h-full grid-rows-2 gap-px bg-line">
          <LinePlot title="Spectrum" view={result.spectrum} {...plotOf(useAdaptive, "spectrum", ranges)} references={["Wanted"]} depth={60} />
          <LinePlot title={LOWER[shown]} view={shown === "time" ? component(result.time, "I") : result[shown]!} {...plotOf(useAdaptive, shown, ranges)} references={["Best fixed filter", "Measurement noise", "True", "True system", "Wanted I"]}
            tabs={<Segmented label="Plot" value={shown} onChange={setChoice} options={offered.map((value) => ({ value, label: SHORT[value] }))} />} />
        </div>
      )}
    </LabPage>
  );
}
