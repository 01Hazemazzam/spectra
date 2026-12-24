import { Section, Toggle } from "../../components/controls";
import { Num, OptionalNum, Pick } from "../../components/fields";
import { LabPage, plotOf, ReadingStrip } from "../../components/LabPage";
import { WINDOWS } from "../../services/schemes";
import { decibel, si } from "../../services/units";
import { createLab } from "../../stores/lab";
import type { LinesView } from "../../types/lab";
import { LinePlot } from "../../visualizations/LinePlot";

type Spec = {
  fs: number; noise_db: number; tone: boolean; tone_frequency: number; tone_db: number; burst: boolean; burst_frequency: number; burst_db: number;
  burst_rate: number; burst_period: number; burst_duty: number; seed: number;
  fft_size: number; averages: number; window: string; method: "ca" | "go" | "so" | "os"; pfa: number; guard: number; train: number;
  block: number; energy_pfa: number; noise_power_db: number | null; frames: number;
};
type Band = { low: number; high: number; peak: number; over_noise_db: number; over_threshold_db: number };
type Result = {
  cfar: LinesView; energy: LinesView; duty: LinesView; found: Band[]; bands: { low: number; high: number; duty: number }[];
  readings: {
    cells: number; cells_detected: number; cells_over_fixed: number; expected_false_alarms: number; factor_db: number; noise_psd_db: number; nominal: boolean;
    noise_power_db: number; noise_known: boolean; blocks: number; blocks_detected: number; occupied_fraction: number; seconds: number;
  };
};
const METHODS = [
  { value: "ca", label: "Cell averaging" }, { value: "go", label: "Greatest of" }, { value: "so", label: "Smallest of" }, { value: "os", label: "Ordered statistic" },
] as const;
const SIZES = [64, 128, 256, 512, 1024, 2048, 4096, 8192].map((value) => ({ value, label: value.toLocaleString("en-US") }));

const useDetection = createLab<Spec, Result>(
  "detection",
  {
    fs: 1e6, noise_db: 0, tone: true, tone_frequency: 2e5, tone_db: -8, burst: true, burst_frequency: -2.2e5, burst_db: 0, burst_rate: 2e4,
    burst_period: 0.02, burst_duty: 0.4, seed: 1, fft_size: 512, averages: 16, window: "rectangular", method: "ca", pfa: 1e-4, guard: 6, train: 24,
    block: 256, energy_pfa: 1e-3, noise_power_db: null, frames: 200,
  },
  ({ fs, noise_db, tone, tone_frequency, tone_db, burst, burst_frequency, burst_db, burst_rate, burst_period, burst_duty, seed, ...detector }) => ({
    ...detector,
    scene: {
      fs, seed,
      components: [{ kind: "noise", power: 10 ** (noise_db / 10) }, ...(tone ? [{ kind: "cosine", frequency: tone_frequency, amplitude: 10 ** (tone_db / 20) }] : [])],
      carriers: burst ? [{ scheme: "qpsk", frequency: burst_frequency, power_db: burst_db, sps: Math.min(4096, Math.max(2, Math.round(fs / burst_rate))), burst_period, burst_duty }] : [],
    },
  }),
);

export function DetectionPage() {
  const { spec, result, ranges, change } = useDetection();
  const r = result?.readings;
  return (
    <LabPage lab={useDetection} fs={spec.fs}
      readings={r && result && (
        <>
          <table className="w-full border-t border-line bg-chassis">
            <caption className="sr-only">Signals found by CFAR</caption>
            <thead><tr className="text-left text-ink-2">{["Found by CFAR", "From", "To", "Over noise", "Over threshold"].map((h) => <th key={h} className="px-3 pt-1.5 font-medium">{h}</th>)}</tr></thead>
            <tbody>
              {result.found.length === 0 && <tr><td colSpan={5} className="px-3 pb-1 text-ink-3">Nothing above the threshold</td></tr>}
              {result.found.slice(0, 4).map((b) => (
                <tr key={b.low} className="reading">
                  <td className="px-3">{si(b.peak, "Hz")}</td><td className="px-3">{si(b.low, "Hz")}</td><td className="px-3">{si(b.high, "Hz")}</td>
                  <td className="px-3">{decibel(b.over_noise_db)} dB</td><td className="px-3">{decibel(b.over_threshold_db)} dB</td>
                </tr>
              ))}
              {result.found.length > 4 && <tr><td colSpan={5} className="px-3 text-ink-3">and {result.found.length - 4} more</td></tr>}
            </tbody>
          </table>
          <ReadingStrip items={[
            ["Cells detected", `${r.cells_detected} of ${r.cells}`],
            ["Over fixed threshold", String(r.cells_over_fixed), "One threshold for the whole band, set from the noise floor. It finds wide signals that CFAR hides."],
            ["Expected false alarms", r.expected_false_alarms.toPrecision(2), r.nominal ? "Per spectrum, in noise alone" : "Per spectrum. Only approximate with this window, because neighbouring cells are correlated."],
            ["Threshold over reference", `${decibel(r.factor_db, 2)} dB`],
            ["Noise floor", `${decibel(r.noise_psd_db, 2)} dB/Hz`],
            ["Noise power", `${decibel(r.noise_power_db, 2)} dB`, r.noise_known ? "As set" : "Estimated from the spectrum"],
            ["Blocks with energy", `${r.blocks_detected} of ${r.blocks}`],
            ["Band in use", `${(100 * r.occupied_fraction).toFixed(1)} %`, "Average over frequency and time"],
            ["Observed", si(r.seconds, "s")],
          ]} />
        </>
      )}
      settings={
        <>
          <Section title="Radio scene">
            <Num label="Sampling rate" value={spec.fs} unit="Hz" min={1000} max={1e10} onChange={(fs) => change({ fs })} />
            <Num label="Noise power" value={spec.noise_db} unit="dB" min={-150} max={60} step={1} onChange={(noise_db) => change({ noise_db })} />
            <Toggle label="Tone" checked={spec.tone} onChange={(tone) => change({ tone })} />
            {spec.tone && (
              <>
                <Num label="Frequency" value={spec.tone_frequency} unit="Hz" onChange={(tone_frequency) => change({ tone_frequency })} />
                <Num label="Level" value={spec.tone_db} unit="dB" min={-150} max={60} step={1} onChange={(tone_db) => change({ tone_db })} />
              </>
            )}
            <Toggle label="Burst transmitter (QPSK)" checked={spec.burst} onChange={(burst) => change({ burst })} />
            {spec.burst && (
              <>
                <Num label="Frequency" value={spec.burst_frequency} unit="Hz" onChange={(burst_frequency) => change({ burst_frequency })} />
                <Num label="Level" value={spec.burst_db} unit="dB" min={-150} max={60} step={1} onChange={(burst_db) => change({ burst_db })} />
                <Num label="Symbol rate" value={spec.burst_rate} unit="Bd" min={spec.fs / 4096} max={spec.fs / 2} onChange={(burst_rate) => change({ burst_rate })} />
                <Num label="Period" value={spec.burst_period} unit="s" min={1e-6} onChange={(burst_period) => change({ burst_period })} />
                <Num label="Share on air" value={spec.burst_duty} min={0.01} max={1} step={0.05} onChange={(burst_duty) => change({ burst_duty })} />
              </>
            )}
            <Num label="Random seed" value={spec.seed} min={0} max={4294967295} whole onChange={(seed) => change({ seed })} />
          </Section>
          <Section title="CFAR over frequency">
            <Pick label="Method" value={spec.method} options={METHODS} onChange={(method) => change({ method })} />
            <Num label="False alarms" value={spec.pfa} min={1e-12} max={0.5} onChange={(pfa) => change({ pfa })} />
            <Num label="Guard cells" value={spec.guard} min={0} max={128} whole onChange={(guard) => change({ guard })} />
            <Num label="Training cells" value={spec.train} min={1} max={512} whole onChange={(train) => change({ train })} />
            <Pick label="FFT size" value={spec.fft_size} options={SIZES} onChange={(fft_size) => change({ fft_size })} />
            <Pick label="Window" value={spec.window} options={WINDOWS} onChange={(window) => change({ window })} />
            <Num label="Averages" value={spec.averages} min={1} max={1000} whole onChange={(averages) => change({ averages })} />
          </Section>
          <Section title="Energy over time">
            <Num label="Block" value={spec.block} unit="samples" min={1} max={1_000_000} whole onChange={(block) => change({ block })} />
            <Num label="False alarms" value={spec.energy_pfa} min={1e-12} max={0.5} onChange={(energy_pfa) => change({ energy_pfa })} />
            <OptionalNum toggle="Noise power is known" label="Noise power" unit="dB" initial={spec.noise_db} min={-150} max={60} step={0.5} value={spec.noise_power_db} onChange={(noise_power_db) => change({ noise_power_db })} />
            <Num label="Spectra" value={spec.frames} min={8} max={5000} whole onChange={(frames) => change({ frames })} />
          </Section>
        </>
      }>
      {result && (
        <div className="grid h-full grid-cols-2 grid-rows-[3fr_2fr] gap-px bg-line">
          <LinePlot className="col-span-2" title="CFAR detector" view={result.cfar} {...plotOf(useDetection, "cfar", ranges)} references={["Fixed threshold"]} />
          <LinePlot title="Energy detector" view={result.energy} {...plotOf(useDetection, "energy", ranges)} references={["Threshold"]} />
          <LinePlot title="Occupancy" view={result.duty} {...plotOf(useDetection, "duty", ranges)} height={[0, 105]} />
        </div>
      )}
    </LabPage>
  );
}
