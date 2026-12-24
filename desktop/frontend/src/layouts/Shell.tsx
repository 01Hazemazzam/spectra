import { Suspense, useEffect, useState } from "react";
import { Button, Segmented } from "../components/controls";
import { GROUPS, WORKSPACES } from "../modules/registry";
import { inDesktop } from "../services/desktop";
import { si } from "../services/units";
import { useApp } from "../stores/app";
import { useStudy } from "../stores/study";

export function Shell() {
  const { connectEngine, checkEngine } = useApp.getState();
  useEffect(() => {
    void connectEngine();
    const timer = setInterval(() => void checkEngine(), 2000);
    return () => clearInterval(timer);
  }, [connectEngine, checkEngine]);

  const workspace = useApp((s) => s.workspace);
  const running = useStudy((s) => s.busy);
  const open = useApp((s) => s.open);
  const Page = WORKSPACES.find((w) => w.id === workspace)?.page;

  return (
    <div className="grid h-full min-w-[1100px] grid-cols-[168px_minmax(0,1fr)] grid-rows-[40px_minmax(0,1fr)]">
      <TopBar />
      <nav aria-label="Workspaces" className="overflow-y-auto border-r border-line py-2">
        {GROUPS.map((group, i) => (
          <ul key={i} className={i ? "mt-2 border-t border-line pt-2" : ""}>
            {group.map(({ id, name, page }) => (
              <li key={id}>
                <button type="button" disabled={!page} aria-current={id === workspace ? "page" : undefined}
                  title={page ? undefined : "Not built yet"} onClick={() => open(id)}
                  className={`h-7 w-full px-3 text-left ${id === workspace ? "bg-ink font-semibold text-chassis" : page ? "text-ink-2 hover:text-ink" : "text-ink-3"}`}>
                  {name}
                  {id === "performance" && running && <span className="ml-2 inline-block size-2 rounded-full bg-good" title="A study is running" role="img" aria-label="A study is running" />}
                </button>
              </li>
            ))}
          </ul>
        ))}
      </nav>
      <main className="min-h-0 min-w-0"><Suspense fallback={null}>{Page && <Page />}</Suspense></main>
    </div>
  );
}

function TopBar() {
  const { theme, setTheme, engine, engineState, engineError, connectEngine } = useApp();
  const { state, fs } = useApp((s) => s.activity);
  const experiment = useApp((s) => s.experiment);
  const name = useApp((s) => WORKSPACES.find((w) => w.id === s.workspace)?.name);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    setSlow(false);
    if (engineState !== "starting") return;
    const timer = setTimeout(() => setSlow(true), 6000);
    return () => clearTimeout(timer);
  }, [engineState]);
  const states = {
    ready: ["bg-good", `Engine ${engine?.version ?? ""} connected`],
    starting: ["bg-ink-3", slow ? "Engine starting. The first time takes about a minute" : "Engine starting"],
    offline: ["bg-critical", "Engine offline"],
  } as const;
  const [dot, text] = states[engineState];
  return (
    <header className="col-span-2 flex items-center gap-6 border-b border-line px-3 text-ink-2">
      <span className="w-[133px] text-[17px] font-semibold tracking-[0.2em] text-ink">SPECTRA</span>
      <span className="w-44 text-[15px] font-semibold text-ink">{name}</span>
      <span className="w-32 whitespace-nowrap" data-state>{state}</span>
      <span className="w-32 whitespace-nowrap">Sampling <span className="reading text-ink">{fs === null ? "none" : si(fs, "Hz")}</span></span>
      <span className="max-w-64 truncate">Experiment <span className="text-ink">{experiment ?? "none"}</span></span>
      <span className="ml-auto flex items-center gap-1.5" role="status">
        <span aria-hidden className={`size-2 rounded-full ${dot}`} />
        <span title={engineError ?? undefined}>{text}</span>
      </span>
      {inDesktop && engineState === "offline" && <Button onClick={() => void connectEngine(true)}>Restart engine</Button>}
      <Segmented label="Theme" value={theme} onChange={setTheme} options={[{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }]} />
    </header>
  );
}
