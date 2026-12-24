import { Button, Section, Segmented, Toggle } from "../../components/controls";
import { Num, Pick } from "../../components/fields";
import { isFsk, LINEAR_SCHEMES, SCHEMES } from "../../services/schemes";
import { grid, gridOf } from "../../services/studies";
import { useStudy } from "../../stores/study";
import { type Channel, ChannelEditor } from "../channel/ChannelEditor";

type Filter = { algorithm: "lms" | "nlms" | "rls"; taps: number; mu: number; forgetting: number; delta: number; snapshots: number };
type Receiver = { frame: { scheme: string; payload_symbols: number; pilot_spacing: number }; timing: string; equalizer: string; equalizer_taps: number; phase: string; coarse_cfo: boolean; fine_cfo: boolean };
type LinkSpec = { symbol_rate: number; seed: number; receiver: Receiver; channel: Channel };
const SEED = 4294967295;

/** Eb/N0 or Es/N0 points of the selected case. */
function Points({ unit, name }: { unit: string; name: string }) {
  const { change, plans, kind, selected } = useStudy();
  const values = plans[kind][selected]!.spec[name] as number[];
  const g = gridOf(values);
  const put = (patch: Partial<typeof g>) => {
    const next = { ...g, ...patch };
    change({ [name]: grid(next.first, Math.max(next.last, next.first), Math.max(next.step, 0.05)) });
  };
  return (
    <>
      <Num label={`${unit} from`} value={g.first} unit="dB" min={-30} max={60} step={1} onChange={(first) => put({ first })} />
      <Num label="to" value={g.last} unit="dB" min={-30} max={60} step={1} onChange={(last) => put({ last })} />
      <Num label="Step" value={g.step} unit="dB" min={0.05} max={20} step={0.5} onChange={(step) => put({ step })} />
    </>
  );
}

/** Settings of the selected case. */
export function CaseEditor() {
  const { kind, plans, selected, change } = useStudy();
  const s = plans[kind][selected]!.spec as Record<string, any>; // the engine checks specifications
  if (kind === "ber") {
    const fsk = isFsk(s.scheme);
    return (
      <>
        <Pick label="Scheme" value={s.scheme} options={SCHEMES} onChange={(scheme) => change({ scheme, ...(isFsk(scheme) && { fading: "none", mode: "waveform" }) })} />
        {fsk
          ? <Toggle label="Coherent receiver" checked={s.fsk_coherent} onChange={(fsk_coherent) => change({ fsk_coherent })} />
          : <Pick label="Channel" value={s.fading as string} options={[{ value: "none", label: "Noise only" }, { value: "rayleigh", label: "Rayleigh fading" }, { value: "rician", label: "Rician fading" }]}
              onChange={(fading) => change({ fading, ...(fading !== "none" && { mode: "symbol" }) })} />}
        {!fsk && s.fading === "rician" && <Num label="K factor" value={s.k_factor_db} unit="dB" min={-40} max={40} step={1} onChange={(k_factor_db) => change({ k_factor_db })} />}
        {!fsk && s.fading === "none" && (
          <Pick label="Model" value={s.mode as string} options={[{ value: "waveform", label: "Pulses and filter" }, { value: "symbol", label: "One sample/symbol" }]} onChange={(mode) => change({ mode })} />
        )}
        {!fsk && s.mode === "waveform" && <Num label="Roll-off" value={s.rolloff} min={0} max={1} step={0.05} onChange={(rolloff) => change({ rolloff })} />}
        <Points unit="Eb/N0" name="ebn0_db" />
      </>
    );
  }
  if (kind === "link") {
    const link = s.link as LinkSpec;
    const r = link.receiver;
    const receiver = (patch: Partial<Receiver>) => change({ link: { ...link, receiver: { ...r, ...patch } } });
    return (
      <>
        <Pick label="Scheme" value={r.frame.scheme} options={LINEAR_SCHEMES} onChange={(scheme) => receiver({ frame: { ...r.frame, scheme } })} />
        <Pick label="Equaliser" value={r.equalizer} options={[{ value: "none", label: "None" }, { value: "zf", label: "Zero forcing" }, { value: "mmse", label: "MMSE" }]} onChange={(equalizer) => receiver({ equalizer })} />
        <Pick label="Timing" value={r.timing} options={[{ value: "preamble", label: "Preamble only" }, { value: "oerder-meyr", label: "Oerder-Meyr" }, { value: "gardner", label: "Gardner loop" }]} onChange={(timing) => receiver({ timing })} />
        <Pick label="Phase" value={r.phase} options={[{ value: "none", label: "No tracking" }, { value: "pilots", label: "Pilots" }, { value: "decisions", label: "Decisions" }]} onChange={(phase) => receiver({ phase })} />
        <Toggle label="Coarse frequency correction" checked={r.coarse_cfo} onChange={(coarse_cfo) => receiver({ coarse_cfo })} />
        <Toggle label="Fine frequency correction" checked={r.fine_cfo} onChange={(fine_cfo) => receiver({ fine_cfo })} />
        <Points unit="Eb/N0" name="ebn0_db" />
      </>
    );
  }
  if (kind === "roc") {
    const energy = s.detector === "energy";
    return (
      <>
        <Pick label="Detector" value={s.detector as string} options={[{ value: "energy", label: "Energy" }, { value: "cfar-ca", label: "CFAR, cell averaging" }, { value: "cfar-go", label: "CFAR, greatest of" }, { value: "cfar-so", label: "CFAR, smallest of" }, { value: "cfar-os", label: "CFAR, ordered" }]}
          onChange={(detector) => change({ detector })} />
        {energy
          ? <>
              <Num label="Samples" value={s.samples} min={1} max={100_000} whole onChange={(samples) => change({ samples })} />
              <Pick label="Signal" value={s.signal as string} options={[{ value: "constant", label: "Constant envelope" }, { value: "gaussian", label: "Gaussian" }]} onChange={(signal) => change({ signal })} />
            </>
          : <Num label="Cells per side" value={s.train} min={1} max={512} whole onChange={(train) => change({ train })} />}
        <Num label={energy ? "SNR, sample" : "SNR, cell"} value={s.snr_db} unit="dB" min={-60} max={60} step={1} onChange={(snr_db) => change({ snr_db })} />
      </>
    );
  }
  if (kind === "convergence") {
    const filters = s.filters as Filter[];
    const put = (i: number, patch: Partial<Filter>) => change({ filters: filters.map((f, k) => (k === i ? { ...f, ...patch } : f)) });
    return (
      <>
        {filters.map((f, i) => (
          <div key={i} className="mb-2 rounded-control bg-screen p-1.5">
            <div className="mb-1.5"><Segmented label={`Algorithm of filter ${i + 1}`} value={f.algorithm} options={[{ value: "lms", label: "LMS" }, { value: "nlms", label: "NLMS" }, { value: "rls", label: "RLS" }]} onChange={(algorithm) => put(i, { algorithm })} /></div>
            {f.algorithm === "rls"
              ? <Num label="Forgetting" value={f.forgetting} min={0.51} max={1} step={0.001} onChange={(forgetting) => put(i, { forgetting })} />
              : <Num label="Step size" value={f.mu} min={1e-6} max={f.algorithm === "nlms" ? 1.99 : 2} step={0.01} onChange={(mu) => put(i, { mu })} />}
            {filters.length > 1 && <div className="flex justify-end"><Button onClick={() => change({ filters: filters.filter((_, k) => k !== i) })}>Remove filter</Button></div>}
          </div>
        ))}
        {filters.length < 4 && <div className="mb-2 flex justify-end"><Button onClick={() => change({ filters: [...filters, filters[filters.length - 1]!] })}>Add filter</Button></div>}
        <Num label="Length" value={filters[0]!.taps} unit="taps" min={1} max={512} whole onChange={(taps) => change({ filters: filters.map((f) => ({ ...f, taps })) })} />
        <Num label="Input colour" value={s.colour} min={0} max={0.99} step={0.1} onChange={(colour) => change({ colour })} />
        <Num label="SNR" value={s.snr_db} unit="dB" min={-20} max={120} step={5} onChange={(snr_db) => change({ snr_db })} />
        <Num label="Samples" value={s.samples} min={100} max={50_000} whole onChange={(samples) => change({ samples })} />
      </>
    );
  }
  const schemes = s.schemes as string[];
  return (
    <>
      <Num label="Symbols" value={s.symbols} min={128} max={16_384} whole onChange={(symbols) => change({ symbols })} />
      <Num label="Trees" value={s.trees} min={10} max={2000} whole onChange={(trees) => change({ trees })} />
      <Num label="Carrier error" value={100 * s.max_cfo} unit="% of rate" min={0} max={5} step={0.5} onChange={(v) => change({ max_cfo: v / 100 })} />
      <Points unit="Es/N0" name="esn0_db" />
      <fieldset className="mt-1 grid grid-cols-3">
        <legend className="text-ink-2">Modulations</legend>
        {SCHEMES.map(({ value, label }) => (
          <Toggle key={value} label={label} checked={schemes.includes(value)}
            onChange={(on) => { const next = SCHEMES.map((x) => x.value as string).filter((x) => (x === value ? on : schemes.includes(x))); if (next.length >= 2) change({ schemes: next }); }} />
        ))}
      </fieldset>
    </>
  );
}

/** Settings that a fair comparison needs to be equal, so they apply to all cases at once. */
export function CommonEditor() {
  const { kind, plans, selected, changeAll, change } = useStudy();
  const s = plans[kind][selected]!.spec as Record<string, any>;
  const all = (patch: Record<string, unknown>) => changeAll(() => patch);
  const seed = kind === "link" ? (s.link as LinkSpec).seed : (s.seed as number);
  const seedField = (
    <Num label="Random seed" value={seed} min={0} max={SEED} whole onChange={(seed) => (kind === "link" ? changeAll((spec) => ({ link: { ...(spec.link as object), seed } })) : all({ seed }))} />
  );
  return (
    <>
      <Section title="All cases">
        {kind === "ber" && <Num label="Bit errors" value={s.min_errors} min={1} max={1e6} whole onChange={(min_errors) => all({ min_errors })} />}
        {kind === "ber" && <Num label="or at most" value={s.max_bits} unit="bits" min={1000} max={1e9} whole onChange={(max_bits) => all({ max_bits })} />}
        {kind === "link" && <Num label="Bit errors" value={s.min_errors} min={1} max={1e6} whole onChange={(min_errors) => all({ min_errors })} />}
        {kind === "link" && <Num label="and at least" value={s.min_frames} unit="frames" min={1} max={100_000} whole onChange={(min_frames) => all({ min_frames })} />}
        {kind === "link" && <Num label="or at most" value={s.max_frames} unit="frames" min={1} max={100_000} whole onChange={(max_frames) => all({ max_frames })} />}
        {kind === "roc" && <Num label="Trials" value={s.trials} min={100} max={1e8} whole onChange={(trials) => all({ trials })} />}
        {kind === "convergence" && <Num label="Runs" value={s.runs} min={1} max={5000} whole onChange={(runs) => all({ runs })} />}
        {kind === "classifier" && <Num label="Training" value={s.train_per_class} unit="per class" min={5} max={5000} whole onChange={(train_per_class) => all({ train_per_class })} />}
        {kind === "classifier" && <Num label="Test" value={s.test_per_class} unit="per class" min={5} max={5000} whole onChange={(test_per_class) => all({ test_per_class })} />}
        {seedField}
        <p className="mt-1 text-ink-3">{{
          ber: "Each point runs until it has enough errors or bits.", link: "Errors in one frame go together, so a point needs several frames.",
          roc: "Few alarms need many trials.", convergence: "More runs give smoother curves.", classifier: "Per modulation and noise level.",
        }[kind]}</p>
      </Section>
      {kind === "link" && (
        <ChannelEditor value={(s.link as LinkSpec).channel} symbolRate={(s.link as LinkSpec).symbol_rate} onChange={(channel) => change({ link: { ...(s.link as LinkSpec), channel } })} />
      )}
    </>
  );
}
