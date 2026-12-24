import { useMemo, useState } from "react";
import { Section, Segmented, Toggle } from "../../components/controls";
import { Num, OptionalNum, Pick, rateReading, theoryReading } from "../../components/fields";
import { LabPage, plotOf, ReadingStrip, tableOf } from "../../components/LabPage";
import { isFsk, SCHEMES } from "../../services/schemes";
import { decibel, si } from "../../services/units";
import { createLab } from "../../stores/lab";
import type { EyeView, LinesView, PointsView, Rate } from "../../types/lab";
import { EyePlot } from "../../visualizations/EyePlot";
import { component } from "../../visualizations/lines";
import { LinePlot } from "../../visualizations/LinePlot";
import { PlanePlot } from "../../visualizations/PlanePlot";

type Spec = {
  scheme: string; symbols: number; symbol_rate: number; sps: number; rolloff: number; span: number; fsk_h: number; fsk_coherent: boolean;
  ebn0_db: number | null; phase_deg: number; cfo_hz: number; timing_offset: number; seed: number;
};
type Result = {
  waveform: LinesView; spectrum: LinesView; eye: EyeView; received?: PointsView; frequency?: LinesView;
  ideal: { points: PointsView; labels: string[] } | null;
  readings: {
    evm?: number; mer_db?: number | null; bits_per_symbol: number; bit_rate: number; fs: number; occupied: [number, number, number]; efficiency: number;
    papr_db: number; ber: Rate; ber_interval: [number, number]; ber_theory: number | null; ser: Rate; ser_interval: [number, number]; ser_theory: number | null;
  };
};

const useModulation = createLab<Spec, Result>("modulation", {
  scheme: "16qam", symbols: 4000, symbol_rate: 1e6, sps: 8, rolloff: 0.25, span: 16, fsk_h: 1, fsk_coherent: false,
  ebn0_db: 14, phase_deg: 0, cfo_hz: 0, timing_offset: 0, seed: 1,
}, undefined, (s) => ({ waveform: [0, 48 / s.symbol_rate], frequency: [0, 48 / s.symbol_rate] }));

export function ModulationPage() {
  const { spec, result, ranges, change } = useModulation();
  const [part, setPart] = useState<"I" | "Q">("I");
  const r = result?.readings;
  const fsk = isFsk(spec.scheme);
  const constellation = useMemo((): PointsView | null => {
    if (!result?.received || !result.ideal) return null;
    return { ...result.received, series: [...result.received.series, ...result.ideal.points.series] };
  }, [result]);

  return (
    <LabPage lab={useModulation} fs={spec.symbol_rate * spec.sps}
      readings={r && (
        <ReadingStrip items={[
          rateReading("Bit error rate", r.ber, r.ber_interval),
          theoryReading("Theory", r.ber_theory),
          rateReading("Symbol error rate", r.ser, r.ser_interval),
          theoryReading("Theory", r.ser_theory),
          r.evm !== undefined && ["EVM", `${(100 * r.evm).toFixed(2)} %`, "Error vector magnitude: RMS error over RMS of the ideal points"],
          r.mer_db != null && ["Modulation error ratio", `${decibel(r.mer_db, 2)} dB`],
          ["Bit rate", si(r.bit_rate, "bit/s")],
          ["99 % bandwidth", si(r.occupied[0], "Hz")],
          ["Efficiency", `${r.efficiency.toFixed(2)} bit/s/Hz`, "Bit rate divided by the 99 % bandwidth"],
          ["Peak to average", `${decibel(r.papr_db, 2)} dB`],
        ]} />
      )}
      settings={
        <>
          <Section title="Modulation">
            <Pick label="Scheme" value={spec.scheme} options={SCHEMES} onChange={(scheme) => change({ scheme })} />
            <Num label="Symbol rate" value={spec.symbol_rate} unit="Bd" min={1} max={1e9} onChange={(symbol_rate) => change({ symbol_rate })} />
            <Num label="Symbols" value={spec.symbols} min={64} max={200_000} whole onChange={(symbols) => change({ symbols })} />
            <Num label="Samples/symbol" value={spec.sps} min={2} max={64} whole onChange={(sps) => change({ sps })} />
            {fsk ? (
              <>
                <Num label="Tone spacing" value={spec.fsk_h} min={0.1} max={8} step={0.5} onChange={(fsk_h) => change({ fsk_h })} />
                <Toggle label="Coherent detection" checked={spec.fsk_coherent} onChange={(fsk_coherent) => change({ fsk_coherent })} />
              </>
            ) : (
              <>
                <Num label="Roll-off" value={spec.rolloff} min={0} max={1} step={0.05} onChange={(rolloff) => change({ rolloff })} />
                <Num label="Pulse length" value={spec.span} unit="symbols" min={4} max={64} step={2} onChange={(v) => change({ span: 2 * Math.round(v / 2) })} />
              </>
            )}
          </Section>
          <Section title="Impairments">
            <OptionalNum toggle="Noise" label="Eb/N0" unit="dB" initial={14} min={-20} max={100} step={1} value={spec.ebn0_db} onChange={(ebn0_db) => change({ ebn0_db })} />
            <Num label="Phase error" value={spec.phase_deg} unit="°" min={-360} max={360} step={5} onChange={(phase_deg) => change({ phase_deg })} />
            <Num label="Freq. error" value={spec.cfo_hz} unit="Hz" step={10} onChange={(cfo_hz) => change({ cfo_hz })} />
            <Num label="Timing error" value={spec.timing_offset} unit="symbols" min={0} max={0.99} step={0.05} onChange={(timing_offset) => change({ timing_offset })} />
            <Num label="Random seed" value={spec.seed} min={0} max={4294967295} whole onChange={(seed) => change({ seed })} />
            <p className="mt-2 text-ink-3">No synchronisation here: each error is visible as it is. The Communication Receiver corrects them.</p>
          </Section>
        </>
      }>
      {result && (
        <div className="grid h-full grid-cols-2 grid-rows-[3fr_2fr] gap-px bg-line">
          {constellation && result.ideal
            ? <PlanePlot name="constellation" title="Constellation" view={constellation} labels={result.ideal.labels} table={tableOf(useModulation, "received")} />
            : result.frequency && <LinePlot title="Instantaneous frequency" view={result.frequency} {...plotOf(useModulation, "frequency", ranges)} />}
          <EyePlot name="eye" title="Eye diagram" view={result.eye} series={result.eye.series.length > 1 ? part : result.eye.series[0]!.name} table={tableOf(useModulation, "eye")}
            choice={result.eye.series.length > 1 && <Segmented label="Component" value={part} onChange={setPart} options={[{ value: "I", label: "I" }, { value: "Q", label: "Q" }]} />} />
          <LinePlot title="Spectrum" view={result.spectrum} {...plotOf(useModulation, "spectrum", ranges)} depth={60} />
          <LinePlot title={`Waveform, ${part}`} view={component(result.waveform, part)} {...plotOf(useModulation, "waveform", ranges)} />
        </div>
      )}
    </LabPage>
  );
}
