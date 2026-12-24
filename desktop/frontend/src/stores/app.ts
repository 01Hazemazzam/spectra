import { create } from "zustand";
import { WORKSPACES } from "../modules/registry";
import { startEngine } from "../services/desktop";
import { health } from "../services/engine";
import type { Health } from "../types/engine";

export type Theme = "dark" | "light";
/** What the top bar says about the open workspace. */
export type Activity = { state: string; fs: number | null };
type App = {
  workspace: string;
  activity: Activity;
  open: (workspace: string) => void;
  /** Name of the experiment that the screen shows, until something else runs. */
  experiment: string | null;
  /** Settings that a laboratory takes over when it opens. */
  pending: { lab: string; screen: object } | null;
  theme: Theme;
  engine: Health | null;
  engineState: "starting" | "ready" | "offline";
  setTheme: (theme: Theme) => void;
  /** Why the engine could not be started. */
  engineError: string | null;
  connectEngine: (restart?: boolean) => Promise<void>;
  checkEngine: () => Promise<void>;
  engineLost: () => void;
};

const fromAddress = (): string => {
  const id = location.hash.slice(1);
  return WORKSPACES.some((w) => w.id === id && w.page) ? id : "overview";
};
const savedTheme = (): Theme => (localStorage.getItem("theme") === "light" ? "light" : "dark");
let misses = 0;
let connecting = false;

export const useApp = create<App>((set, get) => ({
  workspace: fromAddress(),
  activity: { state: "Ready", fs: null },
  open: (workspace) => {
    location.hash = workspace;
    set({ workspace });
  },
  experiment: null,
  pending: null,
  theme: savedTheme(),
  engine: null,
  engineState: "starting",
  engineError: null,
  setTheme: (theme) => {
    localStorage.setItem("theme", theme);
    document.documentElement.dataset.theme = theme;
    set({ theme });
  },
  connectEngine: async (restart = false) => {
    if (connecting) return;
    connecting = true;
    set({ engineState: "starting", engineError: null });
    try {
      await startEngine(restart);
      misses = 0;
    } catch (e) {
      set({ engineState: "offline", engineError: String(e) });
      return;
    } finally {
      connecting = false;
    }
    await get().checkEngine();
  },
  checkEngine: async () => {
    if (connecting) return;
    try {
      const engine = await health();
      misses = 0;
      set({ engine, engineState: "ready", engineError: null });
    } catch {
      misses += 1;
      if (misses >= 3) set({ engineState: "offline" });
    }
  },
  engineLost: () => set({ engineState: "offline" }),
}));

document.documentElement.dataset.theme = savedTheme();
window.addEventListener("hashchange", () => useApp.setState({ workspace: fromAddress() }));
