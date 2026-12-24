import { useState } from "react";
import { Section, Segmented, Toggle } from "../../components/controls";
import { Num, OptionalNum, Pick, rateReading, theoryReading } from "../../components/fields";
import { LabPage, plotOf, ReadingStrip, tableOf } from "../../components/LabPage";
import { LINEAR_SCHEMES } from "../../services/schemes";
import { decibel, si } from "../../services/units";
import { createLab } from "../../stores/lab";
import type { LinesView, PointsView, Rate } from "../../types/lab";
import { LinePlot } from "../../visualizations/LinePlot";
import { Key } from "../../visualizations/Panel";
import { PlanePlot } from "../../visualizations/PlanePlot";
import { type Channel, ChannelEditor, CLEAN } from "../channel/ChannelEditor";

type Frame = { scheme: string; payload_symbols: number; pilot_spacing: number; sps: number; rolloff: number; span: number };
type Receiver = {
  frame: Frame; coarse_cfo: boolean; timing: "preamble" | "oerder-meyr" | "gardner"; timing_bandwidth: number; fine_cfo: boolean; channel_taps: number;
  precursors: number; equalizer: "none" | "zf" | "mmse"; equalizer_taps: number; phase: "none" | "pilots" | "decisions"; phase_bandwidth: number; detection_threshold: number;
};
type Spec = { symbol_rate: number; receiver: Receiver; channel: Channel; ebn0_db: number | null; seed: number };
type Result = {
  waveform: LinesView; spectrum: LinesView; timed?: PointsView; carrier?: PointsView; equalized?: PointsView; final?: PointsView;
  timing?: LinesView; phase?: LinesView; taps?: LinesView; responses?: LinesView;
  readings: {
    detected: boolean; detection_metric: number; ber: Rate; ber_interval: [number, number]; ber_awgn_theory: number | null; cfo_true: number; fs: number;
    start_sample?: number; sync_quality?: number; cfo?: number; evm?: number; sinr_db?: number; sinr_predicted_db?: number;
  };
};
const LOWER = { responses: "Equaliser", taps: "Channel", phase: "Phase", timing: "Timing", spectrum: "Spectrum", waveform: "Waveform" } as const;
const TITLES: Record<keyof typeof LOWER, string> = {
  responses: "Channel and equaliser", taps: "Channel estimate", phase: "Phase tracking", timing: "Timing recovery", spectrum: "Received spectrum", waveform: "Received waveform",
};

const useReceiver = createLab<Spec, Result>("receiver", {
  symbol_rate: 1e6, ebn0_db: 16, seed: 1,
  receiver: {
    frame: { scheme: "16qam", payload_symbols: 2000, pilot_spacing: 16, sps: 8, rolloff: 0.25, span: 16 }, coarse_cfo: true, timing: "gardner", timing_bandwidth: 0.005,
    fine_cfo: true, channel_taps: 8, precursors: 3, equalizer: "mmse", equalizer_taps: 31, phase: "pilots", phase_bandwidth: 0.01, detection_threshold: 0.1,
  },
  channel: {
    ...CLEAN, cfo_hz: 2500, phase_noise_hz: 20, timing_offset: 3.3, clock_ppm: 20,
    paths: [{ delay_s: 0, power_db: 0, phase_deg: 0 }, { delay_s: 1.2e-6, power_db: -8, phase_deg: 60 }],
  },
}, undefined, (s) => ({ waveform: [0, 64 / s.symbol_rate] }));

export function ReceiverPage() {
  const { spec, result, ranges, change } = useReceiver();
  const [choice, setChoice] = useState<keyof typeof LOWER>("responses");
  const r = result?.readings;
  const { receiver, receiver: { frame } } = spec;
  const set = (patch: Partial<Receiver>) => change({ receiver: { ...receiver, ...patch } });
  const setFrame = (patch: Partial<Frame>) => set({ frame: { ...frame, ...patch } });
  const offered = (Object.keys(LOWER) as (keyof typeof LOWER)[]).filter((k) => result?.[k]);
  const shown = result?.[choice] ? choice : "spectrum";
  const stages = [["timed", "1. Timing"], ["carrier", "2. Frequency"], ["equalized", "3. Equaliser"], ["final", "4. Phase"]] as const;

  return (
    <LabPage lab={useReceiver} fs={spec.symbol_rate * frame.sps}
      readings={r && (
        <ReadingStrip items={[
          ["Frame", r.detected ? "Found" : "Not found", `Preamble metric ${r.detection_metric.toFixed(3)}, threshold ${receiver.detection_threshold}`],
          rateReading("Bit error rate", r.ber, r.ber_interval),
          theoryReading("Theory, noise only", r.ber_awgn_theory),
          r.evm !== undefined && ["EVM", `${(100 * r.evm).toFixed(2)} %`, "Against the sent symbols"],
          r.sinr_db !== undefined && ["SINR", `${decibel(r.sinr_db, 2)} dB`, "Measured on the symbols"],
          r.sinr_predicted_db !== undefined && ["SINR predicted", `${decibel(r.sinr_predicted_db, 2)} dB`, "What the receiver expects from its own channel estimate"],
          ["Frequency offset", si(r.cfo_true, "Hz"), "True value, set in the channel"],
          r.cfo !== undefined && ["Estimated offset", si(r.cfo, "Hz"), "From the preamble alone"],
          r.start_sample !== undefined && ["Frame start", `${r.start_sample.toFixed(2)} samples`],
        ]} />
      )}
      settings={
        <>
          <Section title="Transmitter">
            <Pick label="Scheme" value={frame.scheme} options={LINEAR_SCHEMES} onChange={(scheme) => setFrame({ scheme })} />
            <Num label="Symbol rate" value={spec.symbol_rate} unit="Bd" min={1} max={1e9} onChange={(symbol_rate) => change({ symbol_rate })} />
            <Num label="Payload" value={frame.payload_symbols} unit="symbols" min={64} max={50_000} whole onChange={(payload_symbols) => setFrame({ payload_symbols })} />
            <Num label="Pilot every" value={frame.pilot_spacing} unit="symbols" min={0} max={512} whole onChange={(pilot_spacing) => setFrame({ pilot_spacing })} />
            <OptionalNum toggle="Receiver noise" label="Eb/N0" unit="dB" initial={16} min={-20} max={100} step={1} value={spec.ebn0_db} onChange={(ebn0_db) => change({ ebn0_db })} />
            <Num label="Random seed" value={spec.seed} min={0} max={4294967295} whole onChange={(seed) => change({ seed })} />
          </Section>
          <Section title="Receiver">
            <Toggle label="Coarse frequency correction" checked={receiver.coarse_cfo} onChange={(coarse_cfo) => set({ coarse_cfo })} />
            <Toggle label="Fine frequency correction" checked={receiver.fine_cfo} onChange={(fine_cfo) => set({ fine_cfo })} />
            <Pick label="Timing" value={receiver.timing} options={[{ value: "preamble", label: "Preamble only" }, { value: "oerder-meyr", label: "Oerder-Meyr" }, { value: "gardner", label: "Gardner loop" }]} onChange={(timing) => set({ timing })} />
            {receiver.timing === "gardner" && <Num label="Loop width" value={receiver.timing_bandwidth} min={1e-4} max={0.05} step={0.001} onChange={(timing_bandwidth) => set({ timing_bandwidth })} />}
            <Pick label="Equaliser" value={receiver.equalizer} options={[{ value: "none", label: "None" }, { value: "zf", label: "Zero forcing" }, { value: "mmse", label: "MMSE" }]} onChange={(equalizer) => set({ equalizer })} />
            {receiver.equalizer !== "none" && <Num label="Equaliser taps" value={receiver.equalizer_taps} min={1} max={127} whole onChange={(equalizer_taps) => set({ equalizer_taps })} />}
            <Num label="Channel taps" value={receiver.channel_taps} min={1} max={32} whole onChange={(channel_taps) => set({ channel_taps })} />
            <Pick label="Phase" value={receiver.phase} options={[{ value: "none", label: "No tracking" }, { value: "pilots", label: "Pilots" }, { value: "decisions", label: "Decisions" }]} onChange={(phase) => set({ phase })} />
          </Section>
          <ChannelEditor value={spec.channel} symbolRate={spec.symbol_rate} onChange={(channel) => change({ channel })} />
        </>
      }>
      {result && r && (
        <div className="grid h-full grid-rows-[minmax(0,300px)_minmax(0,1fr)] gap-px bg-line">
          {r.detected
            ? <div className="grid min-h-0 grid-cols-4 grid-rows-[28px_minmax(0,1fr)] gap-px">
                <div className="col-span-4 flex items-center gap-3 bg-screen px-3">
                  <span className="font-semibold text-ink">Constellation after each step</span>
                  <Key name="Symbols" color="var(--trace-1)" mark="dot" /><Key name="Ideal" color="var(--ink)" mark="cross" />
                </div>
                {stages.map(([key, title]) => result[key] && <PlanePlot key={key} name={key} title={title} view={result[key]} plain table={tableOf(useReceiver, key)} />)}
              </div>
            : <p className="flex items-center justify-center bg-screen text-ink-2">No frame found: the preamble did not reach the threshold. Raise Eb/N0 or switch on coarse frequency correction.</p>}
          <LinePlot title={TITLES[shown]} view={result[shown]!} {...plotOf(useReceiver, shown, ranges)}
            tabs={<Segmented label="Plot" value={shown} onChange={setChoice} options={offered.map((value) => ({ value, label: LOWER[value] }))} />} />
        </div>
      )}
    </LabPage>
  );
}
