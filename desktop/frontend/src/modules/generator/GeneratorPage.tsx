import { useState } from "react";
import { Button, NumberField, Row, Section, Segmented, Select, Toggle } from "../../components/controls";
import { LabPage, plotOf, ReadingStrip } from "../../components/LabPage";
import { decibel, quantity, si } from "../../services/units";
import { createLab } from "../../stores/lab";
import type { Component } from "../../types/engine";
import type { LinesView } from "../../types/lab";
import { LinePlot } from "../../visualizations/LinePlot";

type Kind = Component["kind"];
type Part = Required<Pick<Component, "kind">> & {
  frequency: number; amplitude: number; phase_deg: number; frequency_end: number; delay: number; band_limited: boolean; power: number;
};
type Spec = { fs: number; duration: number; iq: boolean; components: Part[]; snr_db: number | null; seed: number };
type Result = {
  time: LinesView; spectrum: LinesView; warnings: string[];
  readings: {
    samples: number; duration: number; power_db: number; rms: number; peak: number; papr_db: number | null; mean: number;
    occupied: [width: number, low: number, high: number] | null; noise_power_db: number | null;
  };
};

const KINDS: { value: Kind; label: string }[] = [
  { value: "sine", label: "Sine" }, { value: "cosine", label: "Cosine" }, { value: "square", label: "Square" },
  { value: "triangle", label: "Triangle" }, { value: "sawtooth", label: "Sawtooth" }, { value: "chirp", label: "Chirp" },
  { value: "impulse", label: "Impulse" }, { value: "noise", label: "Noise" },
];
const part = (kind: Kind, change: Partial<Part> = {}): Part => ({
  kind, frequency: 1000, amplitude: 1, phase_deg: 0, frequency_end: 5000, delay: 0.01, band_limited: true, power: 0.01, ...change,
});

/** Only the values a kind uses are sent, so an experiment record shows nothing that had no effect. */
function sentPart(p: Part): object {
  const { kind, frequency, amplitude, phase_deg, frequency_end, delay, band_limited, power } = p;
  if (kind === "noise") return { kind, power };
  if (kind === "impulse") return { kind, amplitude, delay };
  if (kind === "chirp") return { kind, frequency, frequency_end, amplitude, phase_deg };
  if (kind === "sine" || kind === "cosine") return { kind, frequency, amplitude, phase_deg };
  return { kind, frequency, amplitude, phase_deg, band_limited };
}

const useGenerator = createLab<Spec, Result>(
  "generator",
  { fs: 48_000, duration: 0.05, iq: false, snr_db: 30, seed: 1, components: [part("square", { frequency: 400 }), part("sine", { frequency: 6000, amplitude: 0.4 })] },
  (s) => ({ ...s, components: s.components.map(sentPart) }),
);

export function GeneratorPage() {
  const { spec, result, ranges, change } = useGenerator();
  const [open, setOpen] = useState<number | null>(0);
  const edit = (index: number, patch: Partial<Part>) =>
    change({ components: spec.components.map((c, i) => (i === index ? { ...c, ...patch } : c)) });
  const r = result?.readings;

  return (
    <LabPage lab={useGenerator} fs={spec.fs}
      readings={r && (
        <ReadingStrip items={[
          ["Samples", r.samples.toLocaleString("en-US")],
          ["Duration", si(r.duration, "s")],
          ["Power", `${decibel(r.power_db, 2)} dB`, "Mean of |x|², relative to 1"],
          ["RMS", quantity(r.rms, "")],
          ["Peak", quantity(r.peak, "")],
          r.papr_db !== null && ["Peak to average", `${decibel(r.papr_db, 2)} dB`, "Peak power divided by mean power"],
          ["Mean value", quantity(r.mean, "")],
          r.occupied && ["99 % bandwidth", si(r.occupied[0], "Hz"), `From ${si(r.occupied[1], "Hz")} to ${si(r.occupied[2], "Hz")}`],
          r.noise_power_db !== null && ["Added noise", `${decibel(r.noise_power_db, 2)} dB`, "From the signal-to-noise ratio setting"],
        ]} />
      )}
      settings={
        <>
          <Section title="Signal">
            <Row label="Sampling rate"><NumberField label="Sampling rate" value={spec.fs} unit="Hz" min={1} max={1e10} onChange={(fs) => change({ fs })} /></Row>
            <Row label="Duration"><NumberField label="Duration" value={spec.duration} unit="s" min={1e-9} max={1e6} onChange={(duration) => change({ duration })} /></Row>
            <Row label="Samples">
              <Segmented label="Samples" value={spec.iq ? "iq" : "real"} onChange={(v) => change({ iq: v === "iq" })}
                options={[{ value: "real", label: "Real" }, { value: "iq", label: "I/Q" }]} />
            </Row>
            <Toggle label="Add noise" checked={spec.snr_db !== null} onChange={(on) => change({ snr_db: on ? 30 : null })} />
            {spec.snr_db !== null && <Row label="Signal to noise"><NumberField label="Signal to noise ratio" value={spec.snr_db} unit="dB" min={-100} max={200} step={1} format={(v) => `${decibel(v, 1)} dB`} onChange={(snr_db) => change({ snr_db })} /></Row>}
            <Row label="Random seed"><NumberField label="Random seed" value={spec.seed} min={0} max={4294967295} step={1} format={String} onChange={(seed) => change({ seed: Math.round(seed) })} /></Row>
          </Section>
          <Section title="Components" action={
            <select aria-label="Add a component" value="" className="h-6 w-16 cursor-pointer rounded-control border border-line bg-raised px-1.5 text-ink"
              onChange={(e) => { setOpen(spec.components.length); change({ components: [...spec.components, part(e.target.value as Kind, { frequency: spec.fs / 20, frequency_end: spec.fs / 4, delay: spec.duration / 2 })] }); }}>
              <option value="" disabled>Add</option>
              {KINDS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
            </select>
          }>
            <ul className="-mx-1">
              {spec.components.map((c, i) => (
                <li key={i} className={open === i ? "my-1 rounded-control bg-screen pb-1.5" : ""}>
                  <button type="button" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}
                    className="grid h-6 w-full grid-cols-[72px_1fr_64px] items-baseline px-1 text-left hover:text-ink">
                    <span>{KINDS.find((k) => k.value === c.kind)!.label}</span>
                    <span className="reading text-right text-ink-2">{c.kind === "noise" ? "whole band" : c.kind === "impulse" ? si(c.delay, "s") : si(c.frequency, "Hz")}</span>
                    <span className="reading text-right text-ink-2">{quantity(c.kind === "noise" ? c.power : c.amplitude, "").replace(/\.?0+$/, "")}</span>
                  </button>
                  {open === i && <Editor value={c} edit={(p) => edit(i, p)} remove={spec.components.length > 1 ? () => { setOpen(null); change({ components: spec.components.filter((_, n) => n !== i) }); } : undefined} />}
                </li>
              ))}
            </ul>
          </Section>
        </>
      }>
      {result && (
        <div className="grid h-full grid-rows-2 gap-px bg-line">
          <LinePlot title="Waveform" view={result.time} {...plotOf(useGenerator, "time", ranges)} />
          <LinePlot title="Power spectral density" view={result.spectrum} {...plotOf(useGenerator, "spectrum", ranges)}
            {...(result.warnings.length && { note: result.warnings.join(" ") })} />
        </div>
      )}
    </LabPage>
  );
}

function Editor({ value: c, edit, remove }: { value: Part; edit: (patch: Partial<Part>) => void; remove: (() => void) | undefined }) {
  const periodic = c.kind !== "noise" && c.kind !== "impulse";
  const shaped = c.kind === "square" || c.kind === "triangle" || c.kind === "sawtooth";
  return (
    <div className="px-2 pt-1">
      <Row label="Kind"><Select label="Kind" value={c.kind} options={KINDS} onChange={(kind) => edit({ kind })} /></Row>
      {periodic && <Row label={c.kind === "chirp" ? "Start" : "Frequency"}><NumberField label="Frequency" value={c.frequency} unit="Hz" onChange={(frequency) => edit({ frequency })} /></Row>}
      {c.kind === "chirp" && <Row label="End"><NumberField label="End frequency" value={c.frequency_end} unit="Hz" onChange={(frequency_end) => edit({ frequency_end })} /></Row>}
      {c.kind === "noise"
        ? <Row label="Power"><NumberField label="Noise power" value={c.power} min={0} onChange={(power) => edit({ power })} /></Row>
        : <Row label="Amplitude"><NumberField label="Amplitude" value={c.amplitude} min={0} onChange={(amplitude) => edit({ amplitude })} /></Row>}
      {periodic && <Row label="Phase"><NumberField label="Phase" value={c.phase_deg} unit="°" min={-360} max={360} step={5} format={(v) => `${decibel(v, 0)}°`} onChange={(phase_deg) => edit({ phase_deg })} /></Row>}
      {c.kind === "impulse" && <Row label="Position"><NumberField label="Position" value={c.delay} unit="s" min={0} onChange={(delay) => edit({ delay })} /></Row>}
      {shaped && <Toggle label="Band-limited" checked={c.band_limited} onChange={(band_limited) => edit({ band_limited })} />}
      {remove && <div className="flex justify-end"><Button onClick={remove}>Remove</Button></div>}
    </div>
  );
}
