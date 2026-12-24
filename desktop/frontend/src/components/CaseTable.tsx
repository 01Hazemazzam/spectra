import type { Metric } from "../types/study";
import { decibel } from "../services/units";

const figure = ({ value, unit }: Metric): string => {
  if (value === null) return "not reached";
  if (unit === "%") return `${decibel(value, 1)} %`;
  if (unit) return `${decibel(value, 2)} ${unit}`;
  return Number.isInteger(value) ? value.toLocaleString("en-US") : value.toFixed(4);
};
export const duration = (s: number): string => (s < 10 ? `${s.toFixed(1)} s` : s < 90 ? `${Math.round(s)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);

type Line = { label: string; summary?: Metric[] | undefined; seconds?: number | null | undefined };

/** Key figures of all cases. Studies with many figures per case get them as rows instead. */
export function CaseTable({ cases, colored = true, selected, onSelect }: { cases: Line[]; colored?: boolean; selected?: number; onSelect?: ((index: number) => void) | undefined }) {
  const names = [...new Set(cases.flatMap((c) => c.summary?.map((m) => m.name) ?? []))];
  const wide = names.length > 4;
  const mark = (i: number) => colored && <span aria-hidden className="mr-2 inline-block h-0.5 w-3.5 align-middle" style={{ background: `var(--trace-${(i % 4) + 1})` }} />;
  const name = (c: Line, i: number) => (onSelect && cases.length > 1
    ? <button type="button" aria-pressed={i === selected} onClick={() => onSelect(i)} className={`truncate ${i === selected ? "text-ink underline underline-offset-4" : "text-ink-2 hover:text-ink"}`}>{mark(i)}{c.label}</button>
    : <span className="truncate text-ink">{mark(i)}{c.label}</span>);
  const head = "px-2 py-1 text-right font-medium text-ink-2 first:pl-3 first:text-left last:pr-3";
  const cell = "reading px-2 py-0.5 text-right text-ink first:pl-3 first:text-left last:pr-3";
  return (
    <div className="max-h-52 overflow-auto border-t border-line bg-chassis py-1">
      <table className="w-full border-collapse whitespace-nowrap">
        {wide ? (
          <>
            <thead><tr><th scope="col" className={head}>Quantity</th>{cases.map((c, i) => <th key={i} scope="col" className={head}>{name({ ...c }, i)}</th>)}</tr></thead>
            <tbody>
              {names.map((m) => (
                <tr key={m} className="border-t border-line/60"><th scope="row" className="px-3 text-left font-medium text-ink-2">{m}</th>
                  {cases.map((c, i) => { const found = c.summary?.find((s) => s.name === m); return <td key={i} className={`${cell} first:text-right`}>{found ? figure(found) : ""}</td>; })}</tr>
              ))}
              <tr className="border-t border-line/60"><th scope="row" className="px-3 text-left font-medium text-ink-2">Computing time</th>{cases.map((c, i) => <td key={i} className={`${cell} first:text-right`}>{c.seconds != null && duration(c.seconds)}</td>)}</tr>
            </tbody>
          </>
        ) : (
          <>
            <thead><tr>{["Case", ...names, "Computing time"].map((h) => <th key={h} scope="col" className={head}>{h}</th>)}</tr></thead>
            <tbody>
              {cases.map((c, i) => (
                <tr key={i} className="border-t border-line/60"><th scope="row" className="px-3 text-left font-medium">{name(c, i)}</th>
                  {names.map((m) => { const found = c.summary?.find((s) => s.name === m); return <td key={m} className={cell}>{found ? figure(found) : ""}</td>; })}
                  <td className={cell}>{c.seconds != null && duration(c.seconds)}</td></tr>
              ))}
            </tbody>
          </>
        )}
      </table>
    </div>
  );
}
