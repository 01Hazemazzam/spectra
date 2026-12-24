import { type ReactNode, useState } from "react";
import { Button } from "../components/controls";
import { saveFile } from "../services/desktop";
import { useApp } from "../stores/app";
import { plotImage } from "./Plot";

export type Entry = { name: string; color: string; mark?: "line" | "dot" | "cross" | "ring";
  /** Measured points in this shape on a line. */
  points?: { shape: "circle" | "square" | "diamond" | "triangle"; dashed: boolean };
};

/** Frame of every plot: title, legend, the reading under the pointer, and export of picture and data. */
export function Panel({ name, title, legend, reading, note, detail, table, choice, tabs, children, className = "" }: {
  name: string; title: string; legend: Entry[]; reading?: ReactNode; note?: string;
  /** How to read the plot, on a line of its own. */
  detail?: string;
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
    <figure aria-label={title} className={`flex min-h-0 min-w-0 flex-col bg-screen ${className}`}>
      <figcaption className="flex h-8 shrink-0 items-center gap-2 px-3 whitespace-nowrap">
        {tabs ? <span className="shrink-0">{tabs}</span> : <span className="shrink-0 font-semibold text-ink">{title}</span>}
        <span className="flex min-w-0 flex-1 items-center gap-2.5 overflow-hidden">
          {choice}
          {legend.length > 1 && legend.map((e) => <Key key={e.name} {...e} />)}
          {note && <span className="truncate text-ink-3">{note}</span>}
        </span>
        <span className="flex shrink-0 gap-1">
          {table && <Button onClick={() => void save("csv", table)} label={`Save data of ${title}`} title="Every computed point, with units">CSV</Button>}
          <Button onClick={() => void save("png", () => plotImage(name))} label={`Save picture of ${title}`} title="The plot as a PNG picture">PNG</Button>
        </span>
      </figcaption>
      {detail && <p className="shrink-0 truncate px-3 pb-1 text-ink-3" title={detail}>{detail}</p>}
      {problem && <p role="alert" className="shrink-0 px-3 pb-1 text-critical">{problem}</p>}
      <div className="relative min-h-0 flex-1">
        {children}
        {reading && <span aria-hidden className="reading pointer-events-none absolute top-3 right-5 max-w-[calc(100%-96px)] rounded-control bg-screen px-1.5 text-right text-ink">{reading}</span>}
      </div>
    </figure>
  );
}

const SHAPES = { circle: "M11 1.5a3.5 3.5 0 1 0 .01 0z", square: "M8 2h6v6h-6z", diamond: "M11 .8l4.2 4.2-4.2 4.2-4.2-4.2z", triangle: "M11 1l4 7h-8z" };

export function Key({ name, color, mark = "line", points }: Entry) {
  if (points)
    return (
      <span className="flex items-center gap-1.5 text-ink-2">
        <svg aria-hidden width="22" height="10" viewBox="0 0 22 10" fill="none" stroke={color} strokeWidth="1.4">
          <path d="M0 5h22" strokeDasharray={points.dashed ? "4 3" : undefined} />
          <path d={SHAPES[points.shape]} fill="var(--screen)" />
        </svg>
        {name}
      </span>
    );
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
