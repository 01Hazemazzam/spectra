import type { ExperimentRecord, StudyKind } from "../types/study";
import { useApp } from "../stores/app";
import { useStudy } from "../stores/study";
import { isStudy } from "./studies";

/** Show a stored experiment where it was made, with its settings and, for a study, its results. */
export function openExperiment(record: ExperimentRecord): void {
  const app = useApp.getState();
  if (isStudy(record.kind)) {
    const done = record.cases.every((c) => c.result);
    useStudy.getState().load(record.name, record.kind as StudyKind, record.cases, done ? {
      job: null, seconds: record.cases.reduce((sum, c) => sum + (c.seconds ?? 0), 0),
      cases: record.cases.map((c) => ({ label: c.label, result: c.result as never, summary: c.summary, seconds: c.seconds ?? 0 })),
    } : undefined);
    useApp.setState({ experiment: record.name });
    app.open("performance");
  } else {
    const lab = record.kind.replace("lab/", "");
    useApp.setState({ experiment: record.name, pending: record.screen ? { lab, screen: record.screen } : null });
    app.open(lab);
  }
}
