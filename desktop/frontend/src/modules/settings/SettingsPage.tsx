import { type ReactNode, useEffect, useState } from "react";
import { Button, NumberField, Segmented, Toggle } from "../../components/controls";
import { changeSettings, openFolder, readSettings, selfCheck } from "../../services/experiments";
import { useApp } from "../../stores/app";
import type { EngineSettings, SelfCheck } from "../../types/study";

const CHECKS: Record<string, string> = { spectrum: "Spectrum of a known tone", workers: "Error rate against theory, with worker processes", classifier: "Classifier on unseen signals" };

function Item({ title, about, children }: { title: string; about: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[1fr_280px] items-start gap-8 border-b border-line py-3">
      <div><h3 className="font-semibold text-ink">{title}</h3><p className="mt-0.5 max-w-[60ch] text-ink-2">{about}</p></div>
      <div className="space-y-1.5">{children}</div>
    </div>
  );
}

export function SettingsPage() {
  const { engineState, engine, theme, setTheme } = useApp();
  const ready = engineState === "ready";
  const [settings, setSettings] = useState<EngineSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [check, setCheck] = useState<SelfCheck | "running" | null>(null);
  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e));
  useEffect(() => { if (ready) readSettings().then(setSettings, fail); }, [ready]);
  const state = error ? "Halted" : settings ? "Ready" : "Waiting for the engine";
  useEffect(() => useApp.setState({ activity: { state, fs: null } }), [state]);
  const change = (patch: Partial<EngineSettings>) => {
    if (!settings) return;
    const { max_samples, workers } = { ...settings, ...patch };
    setError(null);
    changeSettings({ max_samples, workers }).then(setSettings, fail);
  };
  const run = () => { setCheck("running"); setError(null); selfCheck().then(setCheck, (e) => { setCheck(null); fail(e); }); };

  return (
    <div className="h-full overflow-y-auto bg-screen">
      <div className="mx-auto max-w-[880px] px-6 py-4">
        {error && <p role="alert" className="mb-2 text-critical">{error}</p>}
        <Item title="Theme" about="Dark for the lab, light for bright rooms and for pictures that go into a document.">
          <Segmented label="Theme" value={theme} onChange={setTheme} options={[{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }]} />
        </Item>
        {settings && (
          <>
            <Item title="Largest signal" about="A request with more samples than this is refused with a clear message. A complex sample takes 16 bytes, and most calculations need several copies.">
              <NumberField label="Largest signal in samples" value={settings.max_samples} unit="samples" min={100_000} max={100_000_000} onChange={(v) => change({ max_samples: Math.round(v) })} />
              <p className="text-ink-3">{Math.round((settings.max_samples * 16) / 1e6).toLocaleString("en-US")} MB for one complex signal</p>
            </Item>
            <Item title="Worker processes" about="Long studies are split over several processes. More workers are faster and need more memory, about 110 MB each. The result is the same for any number.">
              <Toggle label="Choose from the free memory" checked={settings.workers === null} onChange={(on) => change({ workers: on ? null : settings.workers_now })} />
              {settings.workers !== null && <NumberField label="Worker processes" value={settings.workers} unit={settings.workers === 1 ? "worker" : "workers"} min={1} max={Math.min(61, settings.processor_threads)} step={1} onChange={(v) => change({ workers: Math.round(v) })} />}
              <p className="text-ink-3">{settings.workers_now} in use, {settings.processor_threads} processor threads</p>
            </Item>
            <Item title="Data folder" about="Experiments and settings are plain JSON files. Copy the folder to back them up.">
              <p className="break-all text-ink select-text">{settings.folder}</p>
              <Button onClick={() => { openFolder().catch(fail); }}>Open folder</Button>
            </Item>
          </>
        )}
        <Item title="Self-check" about="Runs three small calculations with known answers and shows what came out. Use it after installing, or when something looks wrong.">
          <Button disabled={!ready || check === "running"} onClick={run}>{check === "running" ? "Checking" : "Run the check"}</Button>
          {check && check !== "running" && (
            <ul aria-live="polite" className="space-y-1.5">
              {Object.entries(check.checks).map(([name, c]) => (
                <li key={name}><span className={c.ok ? "text-good" : "text-critical"}>{c.ok ? "Passed" : "Failed"}</span> <span className="text-ink">{CHECKS[name] ?? name}</span><br /><span className="text-ink-2">{c.detail}, {c.seconds} s</span></li>
              ))}
            </ul>
          )}
        </Item>
        <Item title="Version" about="SPECTRA works without a network. The window and the engine talk to each other on this computer only.">
          <p className="text-ink">SPECTRA {engine?.version ?? "unknown"}</p>
        </Item>
      </div>
    </div>
  );
}
