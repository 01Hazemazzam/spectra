import { Button, Section, Segmented, Toggle } from "../../components/controls";
import { Num, Pick } from "../../components/fields";
import { decibel, si } from "../../services/units";

export type Path = { delay_s: number; power_db: number; phase_deg: number };
export type Interferer = { kind: "tone" | "band"; frequency: number; bandwidth: number; sir_db: number };
export type Channel = {
  paths: Path[]; fading: "none" | "rayleigh" | "rician"; k_factor_db: number; doppler_hz: number;
  timing_offset: number; clock_ppm: number; cfo_hz: number; phase_deg: number; phase_noise_hz: number;
  interferers: Interferer[]; impulse_probability: number; impulse_power_db: number; seed: number;
};
export const CLEAN: Channel = {
  paths: [{ delay_s: 0, power_db: 0, phase_deg: 0 }], fading: "none", k_factor_db: 8, doppler_hz: 0, timing_offset: 0, clock_ppm: 0, cfo_hz: 0,
  phase_deg: 0, phase_noise_hz: 0, interferers: [], impulse_probability: 0, impulse_power_db: 20, seed: 2,
};

/** Everything that can happen between transmitter and receiver, in the order the engine applies it. */
export function ChannelEditor({ value: c, symbolRate, onChange }: { value: Channel; symbolRate: number; onChange: (channel: Channel) => void }) {
  const change = (patch: Partial<Channel>) => onChange({ ...c, ...patch });
  const path = (i: number, patch: Partial<Path>) => change({ paths: c.paths.map((p, n) => (n === i ? { ...p, ...patch } : p)) });
  const jammer = (i: number, patch: Partial<Interferer>) => change({ interferers: c.interferers.map((p, n) => (n === i ? { ...p, ...patch } : p)) });
  return (
    <>
      <Section title="Paths" action={<Button disabled={c.paths.length >= 8} onClick={() => change({ paths: [...c.paths, { delay_s: c.paths.length / symbolRate, power_db: -6 * c.paths.length, phase_deg: 90 }] })}>Add</Button>}>
        {c.paths.map((p, i) => (
          <details key={i} className="mb-1" open={i > 0 && i === c.paths.length - 1}>
            <summary className="flex h-6 cursor-pointer items-baseline justify-between hover:text-ink">
              <span>Path {i + 1}</span><span className="reading text-ink-2">{si(p.delay_s, "s")}, {decibel(p.power_db, 0)} dB</span>
            </summary>
            <Num label="Delay" value={p.delay_s} unit="s" min={0} onChange={(delay_s) => path(i, { delay_s })} />
            <Num label="Power" value={p.power_db} unit="dB" min={-100} max={60} step={1} onChange={(power_db) => path(i, { power_db })} />
            {c.fading === "none" && <Num label="Phase" value={p.phase_deg} unit="°" min={-360} max={360} step={10} onChange={(phase_deg) => path(i, { phase_deg })} />}
            {c.paths.length > 1 && <div className="flex justify-end"><Button onClick={() => change({ paths: c.paths.filter((_, n) => n !== i) })}>Remove</Button></div>}
          </details>
        ))}
        <div className="my-1.5"><Segmented label="Fading" value={c.fading} onChange={(fading) => change({ fading })}
          options={[{ value: "none", label: "No fading" }, { value: "rayleigh", label: "Rayleigh" }, { value: "rician", label: "Rician" }]} /></div>
        {c.fading === "rician" && <Num label="K factor" value={c.k_factor_db} unit="dB" min={-40} max={60} step={1} onChange={(k_factor_db) => change({ k_factor_db })} />}
        {c.fading !== "none" && <Num label="Doppler" value={c.doppler_hz} unit="Hz" min={0} onChange={(doppler_hz) => change({ doppler_hz })} />}
        {c.fading !== "none" && <Num label="Channel seed" value={c.seed} min={0} max={4294967295} whole onChange={(seed) => change({ seed })} />}
      </Section>
      <Section title="Oscillator and clock">
        <Num label="Freq. offset" value={c.cfo_hz} unit="Hz" onChange={(cfo_hz) => change({ cfo_hz })} />
        <Num label="Phase offset" value={c.phase_deg} unit="°" min={-360} max={360} step={5} onChange={(phase_deg) => change({ phase_deg })} />
        <Num label="Phase noise" value={c.phase_noise_hz} unit="Hz" min={0} onChange={(phase_noise_hz) => change({ phase_noise_hz })} />
        <Num label="Delay" value={c.timing_offset} unit="samples" min={0} step={0.1} onChange={(timing_offset) => change({ timing_offset })} />
        <Num label="Clock error" value={c.clock_ppm} unit="ppm" min={-1000} max={1000} step={5} onChange={(clock_ppm) => change({ clock_ppm })} />
      </Section>
      <Section title="Interference" action={<Button disabled={c.interferers.length >= 4} onClick={() => change({ interferers: [...c.interferers, { kind: "tone", frequency: symbolRate / 5, bandwidth: symbolRate / 5, sir_db: 10 }] })}>Add</Button>}>
        {c.interferers.map((j, i) => (
          <div key={i} className="mb-2 rounded-control bg-screen p-1.5">
            <Pick label="Kind" value={j.kind} options={[{ value: "tone", label: "Tone" }, { value: "band", label: "Noise band" }]} onChange={(kind) => jammer(i, { kind })} />
            <Num label="Frequency" value={j.frequency} unit="Hz" onChange={(frequency) => jammer(i, { frequency })} />
            {j.kind === "band" && <Num label="Bandwidth" value={j.bandwidth} unit="Hz" min={1} onChange={(bandwidth) => jammer(i, { bandwidth })} />}
            <Num label="Signal over it" value={j.sir_db} unit="dB" min={-100} max={200} step={1} onChange={(sir_db) => jammer(i, { sir_db })} />
            <div className="flex justify-end"><Button onClick={() => change({ interferers: c.interferers.filter((_, n) => n !== i) })}>Remove</Button></div>
          </div>
        ))}
        <Toggle label="Impulses" checked={c.impulse_probability > 0} onChange={(on) => change({ impulse_probability: on ? 0.001 : 0 })} />
        {c.impulse_probability > 0 && (
          <>
            <Num label="Probability" value={c.impulse_probability} min={1e-6} max={1} onChange={(impulse_probability) => change({ impulse_probability })} />
            <Num label="Impulse power" value={c.impulse_power_db} unit="dB" min={-60} max={100} step={1} onChange={(impulse_power_db) => change({ impulse_power_db })} />
          </>
        )}
      </Section>
    </>
  );
}
