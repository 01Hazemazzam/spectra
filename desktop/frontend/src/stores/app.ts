import { create } from "zustand";
import { health } from "../services/engine";
import type { Health } from "../types/engine";

export type Theme = "dark" | "light";
type App = {
  theme: Theme;
  engine: Health | null;
  engineState: "starting" | "ready" | "offline";
  setTheme: (theme: Theme) => void;
  checkEngine: () => Promise<void>;
  engineLost: () => void;
};

const savedTheme = (): Theme => (localStorage.getItem("theme") === "light" ? "light" : "dark");
let misses = 0;

export const useApp = create<App>((set) => ({
  theme: savedTheme(),
  engine: null,
  engineState: "starting",
  setTheme: (theme) => {
    localStorage.setItem("theme", theme);
    document.documentElement.dataset.theme = theme;
    set({ theme });
  },
  checkEngine: async () => {
    try {
      const engine = await health();
      misses = 0;
      set({ engine, engineState: "ready" });
    } catch {
      misses += 1;
      if (misses >= 3) set({ engineState: "offline" });
    }
  },
  engineLost: () => set({ engineState: "offline" }),
}));

document.documentElement.dataset.theme = savedTheme();
