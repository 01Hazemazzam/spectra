import { useEffect } from "react";
import { Segmented } from "../components/controls";
import { AnalyzerPage } from "../modules/analyzer/AnalyzerPage";
import { si } from "../services/units";
import { useAnalyzer } from "../stores/analyzer";
import { useApp } from "../stores/app";

const GROUPS = [
  ["Overview"],
  ["Signal Generator", "Spectrum Analyzer", "Modulation Laboratory", "Filter Designer", "Channel Simulator"],
  ["Signal Detection", "Adaptive Filtering", "Communication Receiver"],
  ["Performance Laboratory", "Experiments"],
  ["Documentation", "Settings"],
];
const BUILT = "Spectrum Analyzer";

export function Shell() {
  const checkEngine = useApp((s) => s.checkEngine);
  useEffect(() => {
    void checkEngine();
    const timer = setInterval(() => void checkEngine(), 2000);
    return () => clearInterval(timer);
  }, [checkEngine]);

  return (
    <div className="grid h-full min-w-[1100px] grid-cols-[168px_minmax(0,1fr)] grid-rows-[40px_minmax(0,1fr)]">
      <TopBar />
      <nav aria-label="Workspaces" className="overflow-y-auto border-r border-line py-2">
        {GROUPS.map((group, i) => (
          <ul key={i} className={i ? "mt-2 border-t border-line pt-2" : ""}>
            {group.map((name) => (
              <li key={name}>
                <button type="button" disabled={name !== BUILT} aria-current={name === BUILT ? "page" : undefined}
                  title={name === BUILT ? undefined : "Not built yet"}
                  className={`h-7 w-full px-3 text-left ${name === BUILT ? "bg-ink font-semibold text-chassis" : "text-ink-3"}`}>
                  {name}
                </button>
              </li>
            ))}
          </ul>
        ))}
      </nav>
      <main className="min-h-0 min-w-0"><AnalyzerPage /></main>
    </div>
  );
}

function TopBar() {
  const { theme, setTheme, engine, engineState } = useApp();
  const state = useAnalyzer((s) => (s.error ? "Halted" : s.running ? "Running" : "Stopped"));
  const sweep = useAnalyzer((s) => s.sweepIndex);
  const fs = useAnalyzer((s) => s.fs);
  const states = {
    ready: ["bg-good", `Engine ${engine?.version ?? ""} connected`],
    starting: ["bg-ink-3", "Engine starting"],
    offline: ["bg-critical", "Engine offline"],
  } as const;
  const [dot, text] = states[engineState];
  return (
    <header className="col-span-2 flex items-center gap-6 border-b border-line px-3 text-ink-2">
      <span className="w-[133px] text-[17px] font-semibold tracking-[0.2em] text-ink">SPECTRA</span>
      <span className="text-[15px] font-semibold text-ink">{BUILT}</span>
      <span className="w-32">{state}, sweep <span className="reading text-ink">{sweep}</span></span>
      <span>Sampling <span className="reading text-ink">{si(fs, "Hz")}</span></span>
      <span>Experiment <span className="text-ink">none</span></span>
      <span className="ml-auto flex items-center gap-1.5" role="status">
        <span aria-hidden className={`size-2 rounded-full ${dot}`} />{text}
      </span>
      <Segmented label="Theme" value={theme} onChange={setTheme} options={[{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }]} />
    </header>
  );
}
