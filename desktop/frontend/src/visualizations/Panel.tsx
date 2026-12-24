import { type ReactNode, useState } from "react";
import { Button } from "../components/controls";
import { saveFile } from "../services/desktop";
import { useApp } from "../stores/app";
import { plotImage } from "./Plot";

export type Entry = { name: string; color: string; mark?: "line" | "dot" | "cross" | "ring" };

/** Frame of every plot: title, legend, the reading under the pointer, and export of picture and data. */
export function Panel({ name, title, legend, reading, note, table, choice, tabs, children, className = "" }: {
  name: string; title: string; legend: Entry[]; reading?: ReactNode; note?: string;
  /** All computed points as CSV. */
  table?: () => Promise<Blob>;
  choice?: ReactNode; tabs?: ReactNode;
  children: ReactNode; className?: string;
}) {
  const [problem, setProblem] = useState<string | null>(null);
  const save = async (ending: string, content: () => Promise<Blob>) => {
    try {
      setProblem(null);
      await saveFile(`${useApp.getState().workspace}-${name}.${ending}`, await content());
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <figure aria-label={title} className={`group flex min-h-0 min-w-0 flex-col bg-screen ${className}`}>
      <figcaption className="flex h-8 shrink-0 items-center gap-3 overflow-hidden px-3 whitespace-nowrap">
        {tabs ? <span className="shrink-0">{tabs}</span> : <span className="font-semibold text-ink">{title}</span>}
        {choice}
        {legend.length > 1 && legend.map((e) => <Key key={e.name} {...e} />)}
        {note && <span className="truncate text-ink-3">{note}</span>}
        <span className="reading ml-auto text-ink" aria-hidden>{reading}</span>
        {problem && <span role="alert" className="truncate text-critical">{problem}</span>}
        <span className="flex gap-1 opacity-60 group-focus-within:opacity-100 group-hover:opacity-100">
          {table && <Button onClick={() => void save("csv", table)} label={`Save data of ${title}`} title="Every computed point, with units">CSV</Button>}
          <Button onClick={() => void save("png", () => plotImage(name))} label={`Save picture of ${title}`} title="The plot as a PNG picture">PNG</Button>
        </span>
      </figcaption>
      <div className="relative min-h-0 flex-1">{children}</div>
    </figure>
  );
}

export function Key({ name, color, mark = "line" }: Entry) {
  return (
    <span className="flex items-center gap-1.5 text-ink-2">
      <svg aria-hidden width="14" height="10" viewBox="0 0 14 10" fill="none" stroke={color} strokeWidth="2">
        {mark === "line" && <path d="M0 5h14" />}
        {mark === "dot" && <circle cx="7" cy="5" r="3" fill={color} stroke="none" />}
        {mark === "ring" && <circle cx="7" cy="5" r="3.5" strokeWidth="1.5" />}
        {mark === "cross" && <path d="M4 2l6 6M10 2l-6 6" strokeWidth="1.5" />}
      </svg>
      {name}
    </span>
  );
}
