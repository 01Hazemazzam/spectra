import { useState } from "react";
import { Section, Segmented } from "../../components/controls";
import { Num, OptionalNum, Pick } from "../../components/fields";
import { LabPage, plotOf, ReadingStrip, tableOf } from "../../components/LabPage";
import { LINEAR_SCHEMES } from "../../services/schemes";
import { decibel, si } from "../../services/units";
import { createLab } from "../../stores/lab";
import type { LinesView, PointsView } from "../../types/lab";
import { component } from "../../visualizations/lines";
import { LinePlot } from "../../visualizations/LinePlot";
import { PlanePlot } from "../../visualizations/PlanePlot";
import { type Channel, ChannelEditor, CLEAN } from "./ChannelEditor";

type Spec = { scheme: string; symbols: number; symbol_rate: number; sps: number; rolloff: number; esn0_db: number | null; channel: Channel; seed: number };
type Result = {
  spectrum: LinesView; waveform: LinesView; constellation: PointsView; impulse: LinesView; response: LinesView;
  fading?: LinesView; envelope?: LinesView; phase?: LinesView;
  readings: {
    signal_power_db: number; noise_power_db: number | null; sir_db: number | null; sinr_db: number; evm: number | null; delay_spread: number;
    coherence_bandwidth: number | null; coherence_time: number | null; draws: number | null;
  };
};
const VIEWS = { response: "Response", impulse: "Paths", fading: "Fading", envelope: "Envelope", phase: "Phase", waveform: "Waveform" } as const;
const TITLES: Record<keyof typeof VIEWS, string> = {
  response: "Frequency response", impulse: "Impulse response", fading: "Path gain over time", envelope: "Envelope distribution",
  phase: "Oscillator phase", waveform: "Waveform, in-phase part",
};

const useChannel = createLab<Spec, Result>("channel", {
  scheme: "qpsk", symbols: 4000, symbol_rate: 1e6, sps: 8, rolloff: 0.25, esn0_db: 25, seed: 1,
  channel: { ...CLEAN, paths: [{ delay_s: 0, power_db: 0, phase_deg: 0 }, { delay_s: 0.6e-6, power_db: -9, phase_deg: 70 }] },
}, undefined, (s) => ({ waveform: [0, 48 / s.symbol_rate] }));

export function ChannelPage() {
  const { spec, result, ranges, change } = useChannel();
  const [choice, setChoice] = useState<keyof typeof VIEWS>("response");
  const r = result?.readings;
  const offered = (Object.keys(VIEWS) as (keyof typeof VIEWS)[]).filter((k) => result?.[k]);
  const shown = result?.[choice] ? choice : "response";

  return (
    <LabPage lab={useChannel} fs={spec.symbol_rate * spec.sps}
      readings={r && (
        <ReadingStrip items={[
          ["SINR per symbol", `${decibel(r.sinr_db, 2)} dB`, "Signal to interference and noise after the matched filter, best complex gain removed"],
          r.evm !== null && ["EVM", `${(100 * r.evm).toFixed(2)} %`],
          ["Signal power", `${decibel(r.signal_power_db, 2)} dB`],
          r.noise_power_db !== null && ["Noise power", `${decibel(r.noise_power_db, 2)} dB`, "Over the whole sampled band"],
          r.sir_db !== null && ["Signal to interference", `${decibel(r.sir_db, 2)} dB`],
          r.delay_spread > 0 && ["RMS delay spread", si(r.delay_spread, "s")],
          r.coherence_bandwidth !== null && ["Coherence bandwidth", si(r.coherence_bandwidth, "Hz"), "Rule of thumb: 1 / (5 × delay spread)"],
          r.coherence_time !== null && ["Coherence time", si(r.coherence_time, "s"), "Rule of thumb: 0.423 / Doppler"],
        ]} />
      )}
      settings={
        <>
          <Section title="Transmitter">
            <Pick label="Scheme" value={spec.scheme} options={LINEAR_SCHEMES} onChange={(scheme) => change({ scheme })} />
            <Num label="Symbol rate" value={spec.symbol_rate} unit="Bd" min={1} max={1e9} onChange={(symbol_rate) => change({ symbol_rate })} />
            <Num label="Symbols" value={spec.symbols} min={64} max={200_000} whole onChange={(symbols) => change({ symbols })} />
            <OptionalNum toggle="Receiver noise" label="Es/N0" unit="dB" initial={25} min={-50} max={150} step={1} value={spec.esn0_db} onChange={(esn0_db) => change({ esn0_db })} />
          </Section>
          <ChannelEditor value={spec.channel} symbolRate={spec.symbol_rate} onChange={(channel) => change({ channel })} />
        </>
      }>
      {result && (
        <div className="grid h-full grid-cols-[3fr_2fr] grid-rows-2 gap-px bg-line">
          <LinePlot title="Spectrum" view={result.spectrum} {...plotOf(useChannel, "spectrum", ranges)} depth={60} />
          <PlanePlot name="constellation" title="Constellation" view={result.constellation} table={tableOf(useChannel, "constellation")} />
          <LinePlot className="col-span-2" title={TITLES[shown]} view={shown === "waveform" ? component(result.waveform, "I") : result[shown]!} {...plotOf(useChannel, shown, ranges)}
            references={["Theory"]} {...(shown === "envelope" && r?.draws && { note: `${r.draws.toLocaleString("en-US")} draws` })}
            tabs={<Segmented label="Plot" value={shown} onChange={setChoice} options={offered.map((value) => ({ value, label: VIEWS[value] }))} />} />
        </div>
      )}
    </LabPage>
  );
}
