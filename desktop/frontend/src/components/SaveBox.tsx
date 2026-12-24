import { useState } from "react";
import { type NewExperiment, saveExperiment } from "../services/experiments";
import { useApp } from "../stores/app";
import { Button, Section, TextField } from "./controls";

type Content = NewExperiment extends infer T ? (T extends NewExperiment ? Omit<T, "name" | "notes"> : never) : never;

/** Name and save what is on the screen. `content` is null while there is nothing to save. */
export function SaveBox({ suggestion, content, hint }: { suggestion: string; content: Content | null; hint: string }) {
  const [name, setName] = useState<string | null>(null);
  const [answer, setAnswer] = useState<{ text: string; bad: boolean } | null>(null);
  const shown = name ?? suggestion;
  const save = async () => {
    try {
      const saved = await saveExperiment({ name: shown, ...content! } as NewExperiment);
      useApp.setState({ experiment: saved.name });
      setAnswer({ text: `Saved as “${saved.name}”.`, bad: false });
      setName(null);
    } catch (e) {
      setAnswer({ text: e instanceof Error ? e.message : String(e), bad: true });
    }
  };
  return (
    <Section title="Experiment" action={<Button disabled={!content} onClick={() => void save()}>Save</Button>}>
      <TextField label="Name of the experiment" value={shown} onChange={setName} />
      <p role="status" className={`mt-1 ${answer?.bad ? "text-critical" : "text-ink-3"}`}>{answer && content ? answer.text : hint}</p>
    </Section>
  );
}
