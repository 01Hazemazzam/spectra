import type { EngineSettings, Example, ExperimentOverview, ExperimentRecord, Job, Plan, SelfCheck } from "../types/study";
import { follow, getFile, getJson, post, postJson, remove } from "./engine";

export const startStudy = (plan: Plan): Promise<Job> => postJson("/jobs", plan);
export const cancelStudy = (id: string): Promise<Job> => postJson(`/jobs/${id}/cancel`);
export const followStudy = (id: string, take: (job: Job) => void): Promise<void> => follow(`/jobs/${id}/events`, take);
export const tryClassifier = (body: { case: string; scheme: string; esn0_db: number; seed: number }): Promise<{ votes: Record<string, number>; decision: string }> =>
  postJson("/classifier/try", body);

export type NewExperiment = { name: string; notes?: string } & ({ job: string } | { plan: Plan } | { lab: string; spec: object; screen: object });
type Saved = Extract<ExperimentOverview, { name: string }>;
export const saveExperiment = (body: NewExperiment): Promise<Saved> => postJson("/experiments", body);
export const listExperiments = (): Promise<ExperimentOverview[]> => getJson("/experiments");
export const readExperiment = (id: string): Promise<ExperimentRecord> => getJson(`/experiments/${id}`);
export const changeExperiment = (id: string, body: { name: string; notes: string }): Promise<Saved> => postJson(`/experiments/${id}`, body);
export const deleteExperiment = (id: string): Promise<void> => remove(`/experiments/${id}`);
export const importExperiment = async (file: Blob): Promise<Saved> => (await post("/experiments/import", file)).json();
export const exportExperiment = (id: string, part: "record.json" | "table.csv" | "report.pdf"): Promise<Blob> => getFile(`/experiments/${id}/${part}`);

let examples: Promise<Example[]> | null = null;
/** They never change while the program runs. */
export const listExamples = (): Promise<Example[]> => (examples ??= getJson<Example[]>("/experiments/examples").catch((e) => { examples = null; throw e; }));

export const readSettings = (): Promise<EngineSettings> => getJson("/settings");
export const changeSettings = (body: { max_samples: number; workers: number | null }): Promise<EngineSettings> => postJson("/settings", body);
export const openFolder = (): Promise<object> => postJson("/settings/open-folder");
export const selfCheck = (): Promise<SelfCheck> => postJson("/settings/self-check");
