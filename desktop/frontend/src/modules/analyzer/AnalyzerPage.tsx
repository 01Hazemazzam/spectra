import { useEffect } from "react";
import { Button, NumberField, Row, RunButton, Section, Segmented, Select, Toggle } from "../../components/controls";
import { decibel, si } from "../../services/units";
import { offsetDb, useAnalyzer } from "../../stores/analyzer";
import { useApp } from "../../stores/app";
import { plotImage } from "../../visualizations/Plot";
import { HEAT_CSS } from "../../visualizations/theme";
import { Readings } from "./Readings";
import { SignalList } from "./SignalList";
import { SpectrumPlot } from "./SpectrumPlot";
import { useHeat } from "./useHeat";
import { WaterfallPlot } from "./WaterfallPlot";

const FFT_SIZES = Array.from({ length: 12 }, (_, i) => 2 ** (i + 7)).map((n) => ({ value: n, label: n.toLocaleString("en-US") }));
const WINDOWS = [
  { value: "rectangular", label: "Rectangular" }, { value: "hann", label: "Hann" }, { value: "hamming", label: "Hamming" },
  { value: "blackman", label: "Blackman" }, { value: "kaiser", label: "Kaiser" },
] as const;
const DETECTORS = [
  { value: "mean", label: "Mean" }, { value: "median", label: "Median" }, { value: "max", label: "Maximum" }, { value: "min", label: "Minimum" },
] as const;

export function AnalyzerPage() {
  const ready = useApp((s) => s.engineState === "ready");
  useEffect(() => {
    // At the first start, when the page opens again, and when the engine is back after a failure.
    const { wanted, run } = useAnalyzer.getState();
    if (ready && wanted) run();
  }, [ready]);
  useEffect(() => () => useAnalyzer.getState().pause(), []);
  const state = useAnalyzer((s) => `${s.error ? "Halted" : s.running ? "Running" : "Stopped"}, sweep ${s.sweepIndex}`);
  const fs = useAnalyzer((s) => s.fs);
  useEffect(() => useApp.setState({ activity: { state, fs } }), [state, fs]);

  return (
    <div className="grid h-full min-h-0 grid-cols-[minmax(0,1fr)_272px]">
      <div className="flex min-h-0 min-w-0 flex-col bg-screen">
        <TopBezel />
        <SpectrumPlot />
        <BottomBezel />
        <div className="h-[31%] min-h-32"><WaterfallPlot /></div>
        <Readings />
      </div>
      <aside aria-label="Settings" className="min-h-0 overflow-y-auto border-l border-line bg-chassis">
        <Resolution />
        <Markers />
        <Traces />
        <SignalList />
      </aside>
    </div>
  );
}

/** The border of the screen is the control panel: the values printed there can be edited in place. */
function TopBezel() {
  const { refDb, dbPerDiv, quantity, linear, running, error } = useAnalyzer();
  const { display, run, stop, single, save } = useAnalyzer.getState();
  return (
    <div className="border-b border-line bg-chassis">
      <div className="flex h-9 items-center gap-4 px-3">
        <div className="flex gap-1.5">
          <RunButton running={running} onClick={running ? stop : run} />
          <Button onClick={single}>Single sweep</Button>
        </div>
        <Label text="Reference">
          <NumberField look="bezel" label="Reference level" value={refDb} unit={quantity === "density" ? "dB/Hz" : "dB"} min={-200} max={100} step={5} format={(v) => `${decibel(v, 0)} ${quantity === "density" ? "dB/Hz" : "dB"}`} wide={10} onChange={(v) => display({ refDb: v })} />
        </Label>
        <Label text="Scale">
          <NumberField look="bezel" label="Scale per division" value={dbPerDiv} unit="dB" min={1} max={20} step={1} format={(v) => `${decibel(v, 0)} dB`} onChange={(v) => display({ dbPerDiv: v })} />
          <span>/div</span>
        </Label>
        <div className="ml-auto flex gap-2">
          <Segmented label="Quantity" value={quantity} onChange={(q) => display({ quantity: q })}
            options={[{ value: "level", label: "Power" }, { value: "density", label: "PSD" }]} />
          <Segmented label="Vertical scale" value={linear ? "linear" : "db"} onChange={(v) => display({ linear: v === "linear" })}
            options={[{ value: "db", label: "dB" }, { value: "linear", label: "Linear" }]} />
          <Button onClick={() => void save()} title="Every bin of this sweep, with the settings" label="Save the sweep as CSV">CSV</Button>
          <Button onClick={() => void save(() => plotImage("spectrum"))} title="The spectrum as a PNG picture" label="Save picture of the spectrum">PNG</Button>
        </div>
      </div>
      {error && <p role="alert" className="border-t border-line px-3 py-1.5 text-critical">{error}</p>}
    </div>
  );
}

function BottomBezel() {
  const live = useAnalyzer((s) => s.live);
  const wanted = useAnalyzer((s) => s.settings.averages);
  const { setRange, fullSpan } = useAnalyzer.getState();
  if (!live) return <div className="h-8" />;
  const { low, high } = live;
  const [center, span] = [(low + high) / 2, high - low];
  const step = span / 100;
  return (
    <div className="flex h-8 items-center gap-3 border-y border-line bg-chassis px-3">
      <Label text="Center">
        <NumberField look="bezel" wide={10} label="Center frequency" value={center} unit="Hz" step={step} format={(v) => si(v, "Hz", step / 10)} onChange={(c) => setRange(c - span / 2, c + span / 2)} />
      </Label>
      <Label text="Span">
        <NumberField look="bezel" wide={10} label="Span" value={span} unit="Hz" min={1} format={(v) => si(v, "Hz")} onChange={(s) => setRange(center - s / 2, center + s / 2)} />
      </Label>
      <Button onClick={fullSpan}>Full span</Button>
      <Legend />
      <div className="ml-auto flex gap-3 whitespace-nowrap text-ink-2">
        <span>Resolution <b className="reading font-normal text-ink">{si(live.enbw_hz, "Hz")}</b></span>
        <span title={live.averages < wanted ? "The sample limit does not allow more averages at this span" : undefined}>
          Averages <b className="reading font-normal text-ink">{live.averages < wanted ? `${live.averages} of ${wanted}` : live.averages}</b>
        </span>
      </div>
    </div>
  );
}

/** The colour key of the waterfall, with both ends editable. Values are shown in the unit of the spectrum. */
function Legend() {
  const theme = useApp((s) => s.theme);
  const chosen = useAnalyzer((s) => s.heat !== null);
  const quantity = useAnalyzer((s) => s.quantity);
  const offset = useAnalyzer((s) => (s.live ? offsetDb(s.quantity, s.live.enbw_hz) : 0));
  const display = useAnalyzer((s) => s.display);
  const [low, high] = useHeat();
  const unit = quantity === "density" ? "dB/Hz" : "dB";
  const end = (label: string, value: number, apply: (v: number) => void) => (
    <NumberField look="bezel" wide={6} label={label} value={Math.round(value + offset)} unit={unit} step={5}
      format={(v) => decibel(v, 0)} onChange={(v) => apply(v - offset)} />
  );
  return (
    <Label text="Colours">
      {end("Lowest waterfall colour", low, (v) => display({ heat: [Math.min(v, high - 1), high] }))}
      <span aria-hidden className="h-2.5 w-14 border border-line" style={{ background: HEAT_CSS[theme] }} />
      {end("Highest waterfall colour", high, (v) => display({ heat: [low, Math.max(v, low + 1)] }))}
      <span>{unit}</span>
      {chosen && <Button onClick={() => display({ heat: null })} title="Follow the noise and the strongest signal">Auto</Button>}
    </Label>
  );
}

function Label({ text, children }: { text: string; children: React.ReactNode }) {
  return <div className="flex items-center gap-1 text-ink-2">{text}{children}</div>;
}

function Resolution() {
  const s = useAnalyzer((a) => a.settings);
  const configure = useAnalyzer((a) => a.configure);
  return (
    <Section title="Resolution">
      <Row label="FFT size"><Select label="FFT size" value={s.fft_size} options={FFT_SIZES} onChange={(fft_size) => configure({ fft_size })} /></Row>
      <Row label="Window"><Select label="Window" value={s.window} options={WINDOWS} onChange={(window) => configure({ window })} /></Row>
      {s.window === "kaiser" && (
        <Row label="Kaiser beta"><NumberField label="Kaiser beta" value={s.beta} min={0} max={50} step={0.5} onChange={(beta) => configure({ beta })} /></Row>
      )}
      <Row label="Averages"><NumberField label="Averages" value={s.averages} min={1} max={2000} step={1} onChange={(v) => configure({ averages: Math.round(v) })} /></Row>
      <Row label="Overlap">
        <NumberField label="Overlap" value={s.overlap} min={0} max={0.95} step={0.05} unit="%" format={(v) => `${Math.round(v * 100)} %`} onChange={(v) => configure({ overlap: v >= 1 ? v / 100 : v })} />
      </Row>
      <Row label="Detector"><Select label="Detector" value={s.detector} options={DETECTORS} onChange={(detector) => configure({ detector })} /></Row>
    </Section>
  );
}

function Markers() {
  const { settings, show } = useAnalyzer();
  const { configure, display } = useAnalyzer.getState();
  return (
    <Section title="Markers">
      <Toggle label="Peaks" checked={show.peaks} onChange={(peaks) => display({ show: { ...show, peaks } })} />
      <Toggle label="Noise floor" checked={show.noise} onChange={(noise) => display({ show: { ...show, noise } })} />
      <Toggle label="Occupied band (99 % of the power)" checked={show.occupied} onChange={(occupied) => display({ show: { ...show, occupied } })} />
      <div className="h-1" />
      <Row label="Threshold">
        <NumberField label="Peak threshold over noise" value={settings.peak_threshold_db} unit="dB" min={3} max={100} step={1} format={(v) => `${decibel(v, 0)} dB`} onChange={(peak_threshold_db) => configure({ peak_threshold_db })} />
      </Row>
      <Row label="Excursion">
        <NumberField label="Peak excursion" value={settings.peak_excursion_db} unit="dB" min={0} max={60} step={1} format={(v) => `${decibel(v, 0)} dB`} onChange={(peak_excursion_db) => configure({ peak_excursion_db })} />
      </Row>
      <Row label="Most peaks"><NumberField label="Most peaks" value={settings.max_peaks} min={0} max={20} step={1} onChange={(v) => configure({ max_peaks: Math.round(v) })} /></Row>
    </Section>
  );
}

function Traces() {
  const held = useAnalyzer((s) => s.held);
  const hasLive = useAnalyzer((s) => s.live !== null);
  const { hold, releaseHeld } = useAnalyzer.getState();
  return (
    <Section title="Traces" action={<Button disabled={!hasLive} onClick={hold} title="Keep a copy to compare with. Up to three; the oldest goes first.">Hold</Button>}>
      <ul>
        {["Live", ...held.map((t) => `Held, ${si(t.enbw_hz, "Hz", undefined, 3)} resolution`)].map((name, i) => (
          <li key={i} className="flex h-6 items-center gap-2 text-ink-2">
            <span aria-hidden className="h-0.5 w-5" style={{ background: `var(--trace-${i + 1})` }} />
            <span className="text-ink">{i + 1}</span>{name}
          </li>
        ))}
      </ul>
      {held.length > 0 && <Button onClick={releaseHeld}>Remove held traces</Button>}
    </Section>
  );
}
