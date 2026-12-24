import { create } from "zustand";
import { EngineOffline } from "../services/engine";
import { cancelStudy, followStudy, startStudy } from "../services/experiments";
import { autoLabel, DEFAULTS, freeLabel, MAX_CASES, plainCases } from "../services/studies";
import type { Case, CaseResult, Job, StudyKind } from "../types/study";
import { useApp } from "./app";

/** A case on the screen. Its name follows the settings until the user types one. */
export type ScreenCase = Case & { named?: boolean };
/** What was run or loaded. It stays on the screen while the settings change. */
export type Outcome = { kind: StudyKind; cases: (CaseResult & { label: string })[]; job: string | null; seconds: number; plan: string };

type Study = {
  kind: StudyKind;
  plans: Record<StudyKind, ScreenCase[]>;
  selected: number;
  outcomes: Partial<Record<StudyKind, Outcome>>;
  job: Job | null;
  busy: boolean;
  error: string | null;
  /** Name of the example or experiment that was loaded. */
  title: string | null;
  setKind: (kind: StudyKind) => void;
  select: (index: number) => void;
  /** Change one case. */
  change: (patch: Record<string, unknown>) => void;
  /** Change the same field in every case. */
  changeAll: (patch: (spec: Record<string, unknown>) => Record<string, unknown>) => void;
  rename: (label: string) => void;
  add: () => void;
  removeCase: () => void;
  load: (title: string, kind: StudyKind, cases: Case[], outcome?: Omit<Outcome, "kind" | "plan">) => void;
  run: () => Promise<void>;
  cancel: () => void;
};

const first = (kind: StudyKind): ScreenCase[] => [{ label: autoLabel(kind, DEFAULTS[kind]), spec: DEFAULTS[kind] }];
export const planText = (kind: StudyKind, cases: readonly Case[]): string => JSON.stringify([kind, plainCases(cases)]);

export const useStudy = create<Study>((set, get) => {
  const cases = () => get().plans[get().kind];
  const put = (next: ScreenCase[], selected = get().selected) =>
    set({ plans: { ...get().plans, [get().kind]: next }, selected: Math.min(selected, next.length - 1), error: null });
  const others = (index: number) => cases().filter((_, i) => i !== index).map((c) => c.label);

  function show(job: Job, plan: string): void {
    const found = (job.result ?? job.partial)?.cases;
    set({ job });
    if (!found?.length) return;
    set({ outcomes: { ...get().outcomes, [job.kind]: {
      kind: job.kind, job: job.state === "done" ? job.id : null, seconds: job.seconds, plan,
      cases: found.map((c, i) => ({ ...c, label: job.labels[i]! })),
    } } });
  }

  return {
    kind: "ber",
    plans: { ber: first("ber"), link: first("link"), roc: first("roc"), convergence: first("convergence"), classifier: first("classifier") },
    selected: 0,
    outcomes: {},
    job: null,
    busy: false,
    error: null,
    title: null,
    setKind: (kind) => set({ kind, selected: 0, error: null, title: null }),
    select: (selected) => set({ selected }),
    change: (patch) => {
      const { selected, kind } = get();
      put(cases().map((c, i) => {
        if (i !== selected) return c;
        const spec = { ...c.spec, ...patch };
        return { ...c, spec, label: c.named ? c.label : freeLabel(autoLabel(kind, spec), others(i)) };
      }));
    },
    changeAll: (patch) => put(cases().map((c) => ({ ...c, spec: { ...c.spec, ...patch(c.spec) } }))),
    rename: (label) => {
      const { selected } = get();
      put(cases().map((c, i) => (i === selected ? { ...c, label: freeLabel(label, others(i)), named: true } : c)));
    },
    add: () => {
      const list = cases();
      if (list.length >= MAX_CASES) return;
      const base = list[get().selected]!;
      put([...list, { spec: base.spec, label: freeLabel(autoLabel(get().kind, base.spec), list.map((c) => c.label)) }], list.length);
    },
    removeCase: () => {
      const { selected } = get();
      if (cases().length > 1) put(cases().filter((_, i) => i !== selected), Math.max(selected - 1, 0));
    },
    load: (title, kind, list, outcome) => {
      const next: ScreenCase[] = list.slice(0, MAX_CASES).map((c) => ({ label: c.label, spec: c.spec, named: true }));
      const { [kind]: _, ...rest } = get().outcomes;
      set({
        title, kind, selected: 0, error: null, plans: { ...get().plans, [kind]: next },
        outcomes: outcome ? { ...rest, [kind]: { ...outcome, kind, plan: planText(kind, next) } } : rest,
      });
    },
    run: async () => {
      if (get().busy) return;
      const { kind } = get();
      const plan = planText(kind, cases());
      set({ busy: true, error: null });
      useApp.setState({ experiment: null });
      try {
        const job = await startStudy({ kind, cases: plainCases(cases()) });
        const { [kind]: _, ...rest } = get().outcomes;
        set({ outcomes: rest });
        show(job, plan);
        await followStudy(job.id, (state) => show(state, plan));
        const end = get().job!;
        if (end.state === "failed") set({ error: end.error });
        else if (end.state !== "done" && end.state !== "cancelled") throw new EngineOffline("The engine stopped during the study.");
      } catch (e) {
        if (e instanceof EngineOffline) useApp.getState().engineLost();
        set({ error: e instanceof Error ? e.message : String(e) });
      } finally {
        set({ busy: false });
      }
    },
    cancel: () => {
      const { job } = get();
      if (job) void cancelStudy(job.id).catch((e) => set({ error: String(e) }));
    },
  };
});
