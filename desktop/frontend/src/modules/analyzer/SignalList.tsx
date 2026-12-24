import { useState } from "react";
import { NumberField, Row, Section, Segmented, Select, Toggle } from "../../components/controls";
import { decibel, si } from "../../services/units";
import { inBand, minSamplesPerSymbol, samplesPerSymbol, type Signal, useAnalyzer } from "../../stores/analyzer";

const SCHEMES = [
  ["bpsk", "BPSK"], ["qpsk", "QPSK"], ["8psk", "8PSK"], ["16qam", "16-QAM"], ["64qam", "64-QAM"],
  ["2ask", "2-ASK"], ["4ask", "4-ASK"], ["2fsk", "2-FSK"], ["4fsk", "4-FSK"],
].map(([value, label]) => ({ value: value!, label: label! }));
const TYPES = [
  { value: "carrier", label: "Carrier" },
  { value: "tone", label: "Tone" },
  { value: "chirp", label: "Chirp" },
  { value: "noise", label: "Noise" },
] as const;

const nameOf = (s: Signal) =>
  s.type === "carrier" ? SCHEMES.find((m) => m.value === s.scheme)!.label : TYPES.find((t) => t.value === s.type)!.label;

export function SignalList() {
  const { signals, fs, iq } = useAnalyzer();
  const { addSignal, editSignal, removeSignal, setBand } = useAnalyzer.getState();
  const [open, setOpen] = useState<number | null>(null);

  return (
    <Section
      title="Signals"
      action={
        <select aria-label="Add a signal" value="" className="h-6 w-16 cursor-pointer rounded-control border border-line bg-raised px-1.5 text-ink"
          onChange={(e) => setOpen(addSignal(e.target.value as Signal["type"]))}>
          <option value="" disabled>Add</option>
          {TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
      }
    >
      <ul className="-mx-1 mb-2">
        {signals.map((s) => (
          <li key={s.id} className={open === s.id ? "my-1 rounded-control bg-screen pb-1.5" : ""}>
            <div className="flex h-6 items-center gap-1.5 px-1">
              <input type="checkbox" className="size-3.5 accent-ink" checked={s.on} aria-label={`${nameOf(s)} on`}
                onChange={(e) => editSignal(s.id, { on: e.target.checked })} />
              <button type="button" aria-expanded={open === s.id} onClick={() => setOpen(open === s.id ? null : s.id)}
                title={inBand(s, fs, iq) ? undefined : "Not measured: this sampling rate and sample type cannot carry its frequency"}
                className={`grid flex-1 grid-cols-[52px_1fr_52px] items-baseline text-left hover:text-ink ${s.on && inBand(s, fs, iq) ? "" : "opacity-55"}`}>
                <span>{nameOf(s)}</span>
                <span className="reading text-right text-ink-2">{s.type === "noise" ? "whole band" : inBand(s, fs, iq) ? si(s.frequency, "Hz") : "out of band"}</span>
                <span className="reading text-right text-ink-2">{decibel(s.levelDb, 0)} dB</span>
              </button>
            </div>
            {open === s.id && <Editor signal={s} fs={fs} iq={iq} edit={(c) => editSignal(s.id, c)}
              remove={() => { setOpen(null); removeSignal(s.id); }} />}
          </li>
        ))}
      </ul>
      <Row label="Sampling rate">
        <NumberField label="Sampling rate" value={fs} unit="Hz" min={1000} max={1e10} onChange={(v) => setBand(v, iq)} />
      </Row>
      <Row label="Samples">
        <Segmented label="Samples" value={iq ? "iq" : "real"} onChange={(v) => setBand(fs, v === "iq")}
          options={[{ value: "iq", label: "I/Q" }, { value: "real", label: "Real" }]} />
      </Row>
    </Section>
  );
}

function Editor({ signal: s, fs, iq, edit, remove }: {
  signal: Signal; fs: number; iq: boolean; edit: (change: Partial<Signal>) => void; remove: () => void;
}) {
  const top = fs / 2 - 1;
  const bottom = iq ? -top : 0;
  const actualRate = fs / samplesPerSymbol(fs, s.symbolRate, s.scheme);
  return (
    <div className="px-2 pt-1">
      {s.type === "carrier" && (
        <Row label="Modulation">
          <Select label="Modulation" value={s.scheme} options={SCHEMES} onChange={(scheme) => edit({ scheme })} />
        </Row>
      )}
      {s.type !== "noise" && (
        <Row label={s.type === "chirp" ? "Start" : "Frequency"}>
          <NumberField label="Frequency" value={s.frequency} unit="Hz" min={bottom} max={top} step={fs / 1000} onChange={(frequency) => edit({ frequency })} />
        </Row>
      )}
      {s.type === "chirp" && (
        <Row label="End">
          <NumberField label="End frequency" value={s.frequencyEnd} unit="Hz" min={bottom} max={top} step={fs / 1000} onChange={(frequencyEnd) => edit({ frequencyEnd })} />
        </Row>
      )}
      <Row label="Power">
        <NumberField label="Power" value={s.levelDb} min={-150} max={60} step={1} format={(v) => `${decibel(v)} dB`} unit="dB" onChange={(levelDb) => edit({ levelDb })} />
      </Row>
      {s.type === "carrier" && (
        <>
          <Row label="Symbol rate">
            <NumberField label="Symbol rate" value={actualRate} unit="Bd" min={fs / 2000} max={fs / minSamplesPerSymbol(s.scheme)}
              onChange={(symbolRate) => edit({ symbolRate })} />
          </Row>
          {!s.scheme.endsWith("fsk") && (
            <Row label="Roll-off">
              <NumberField label="Roll-off" value={s.rolloff} min={0} max={1} step={0.05} format={(v) => v.toFixed(2)} onChange={(rolloff) => edit({ rolloff })} />
            </Row>
          )}
          <Toggle label="Send in bursts" checked={s.burst} onChange={(burst) => edit({ burst })} />
          {s.burst && (
            <>
              <Row label="Period">
                <NumberField label="Burst period" value={s.burstPeriod} unit="s" min={1e-6} max={100} onChange={(burstPeriod) => edit({ burstPeriod })} />
              </Row>
              <Row label="On time">
                <NumberField label="Burst on time" value={s.burstDuty} min={0.01} max={1} step={0.05} format={(v) => `${Math.round(v * 100)} %`}
                  onChange={(v) => edit({ burstDuty: v > 1 ? v / 100 : v })} />
              </Row>
            </>
          )}
        </>
      )}
      <button type="button" className="mt-1 text-ink-2 underline underline-offset-2 hover:text-ink" onClick={remove}>Remove</button>
    </div>
  );
}
