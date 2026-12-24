import { type ReactNode, useEffect, useId, useRef, useState } from "react";
import { parseSi, prefixed, si } from "../services/units";

const box =
  "h-6 min-w-0 rounded-control border border-line bg-raised px-1.5 text-ink hover:border-ink-3 disabled:opacity-40";

type NumberProps = {
  label: string;
  value: number;
  unit?: string;
  min?: number;
  max?: number;
  step?: number;
  onChange: (value: number) => void;
  /** Bezel width in characters. Fixed, so the controls beside it do not move. */
  wide?: number;
  /** bezel: sits on the border of the screen, as wide as its reading. */
  look?: "field" | "bezel";
  format?: (value: number) => string;
};

/** Counts and seeds in full, with a thin space every three digits. */
const plain = (v: number, unit: string) =>
  (Number.isInteger(v) ? String(v).replace(/\B(?=(\d{3})+$)/g, Math.abs(v) >= 1e4 ? "\u202f" : "") : String(+v.toPrecision(7))).replace(/-/g, "−") + (unit && `\u202f${unit}`);

/** Accepts engineering notation such as "200k" or "1.5 MHz". Arrow keys step, Esc restores. */
export function NumberField({ label, value, unit = "", min = -Infinity, max = Infinity, step, onChange, look = "field", wide = 8, format }: NumberProps) {
  const show = format ?? ((v: number) => (prefixed(unit) ? si(v, unit, undefined, 7) : plain(v, unit)));
  const [draft, setDraft] = useState<string | null>(null);
  const [wrong, setWrong] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const text = draft ?? show(value);

  const apply = (next: number) => {
    const limited = Math.min(Math.max(next, min), max);
    if (limited !== value) onChange(limited);
  };
  const commit = () => {
    if (draft === null) return;
    const parsed = parseSi(draft, unit);
    setDraft(null);
    setWrong(parsed === null);
    if (parsed !== null) apply(parsed);
  };
  useEffect(() => {
    if (!wrong) return;
    const timer = setTimeout(() => setWrong(false), 1600);
    return () => clearTimeout(timer);
  }, [wrong]);

  return (
    <input
      ref={input}
      aria-label={label}
      aria-invalid={wrong}
      title={wrong ? `Not a number. Try ${show(value)}` : step ? "Type a value such as " + show(value) + ". Arrow keys step, with Shift ten times." : undefined}
      className={`reading text-right ${wrong ? "!border-critical" : ""} ${
        look === "bezel"
          ? "h-[22px] rounded-control border border-line bg-raised px-1.5 text-[13px] text-ink hover:border-ink-3"
          : `${box} w-full`
      }`}
      style={look === "bezel" ? { width: `${wide}ch` } : undefined}
      value={text}
      spellCheck={false}
      onChange={(e) => setDraft(e.target.value)}
      onFocus={(e) => e.target.select()}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === "Enter") {
          commit();
          requestAnimationFrame(() => input.current?.select());
        } else if (e.key === "Escape") {
          setDraft(null);
          input.current?.blur();
        } else if ((e.key === "ArrowUp" || e.key === "ArrowDown") && step) {
          e.preventDefault();
          apply(value + (e.key === "ArrowUp" ? step : -step) * (e.shiftKey ? 10 : 1));
        }
      }}
    />
  );
}

/** Applies on Enter or when the field is left. An empty name is refused. */
export function TextField({ label, value, onChange, placeholder }: { label: string; value: string; onChange: (value: string) => void; placeholder?: string }) {
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => {
    if (draft !== null && draft.trim() && draft.trim() !== value) onChange(draft.trim());
    setDraft(null);
  };
  return (
    <input aria-label={label} className={`${box} w-full select-text`} value={draft ?? value} placeholder={placeholder} spellCheck={false} maxLength={80}
      onChange={(e) => setDraft(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === "Enter") commit(); else if (e.key === "Escape") setDraft(null); }} />
  );
}

type Option<T> = { value: T; label: string };

export function Select<T extends string | number>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly Option<T>[]; onChange: (value: T) => void;
}) {
  return (
    <select
      aria-label={label}
      className={`${box} w-full cursor-pointer`}
      value={String(value)}
      onChange={(e) => onChange(options.find((o) => String(o.value) === e.target.value)!.value)}
    >
      {options.map((o) => (
        <option key={String(o.value)} value={String(o.value)}>{o.label}</option>
      ))}
    </select>
  );
}

export function Segmented<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly Option<T>[]; onChange: (value: T) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex h-6 overflow-hidden rounded-control border border-line">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={o.value === value}
          className={`flex-1 px-2 whitespace-nowrap ${o.value === value ? "bg-ink text-chassis" : "bg-raised text-ink-2 hover:text-ink"}`}
          onClick={() => onChange(o.value)}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Toggle({ label, checked, onChange, disabled }: { label: string; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean }) {
  return (
    <label className={`flex h-6 items-center gap-2 ${disabled ? "text-ink-3" : "cursor-pointer text-ink-2 hover:text-ink"}`}>
      <input type="checkbox" className="size-3.5 accent-ink" disabled={disabled} checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

export function Button({ children, onClick, disabled, title, label }: {
  children: ReactNode; onClick: () => void; disabled?: boolean; title?: string; label?: string;
}) {
  return (
    <button
      type="button"
      title={title}
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      className="h-[22px] rounded-control border border-line bg-raised px-2 whitespace-nowrap text-ink enabled:hover:border-ink-3 disabled:opacity-40"
    >
      {children}
    </button>
  );
}

/** Starts and stops a measurement. The lamp shows that it runs; the text says what a press will do. */
export function RunButton({ running, onClick, disabled }: { running: boolean; onClick: () => void; disabled?: boolean }) {
  return (
    <button type="button" onClick={onClick} disabled={disabled}
      className={`flex h-6 w-[66px] items-center gap-2 rounded-control border px-2 font-semibold disabled:opacity-40 ${running ? "border-line bg-raised text-ink enabled:hover:border-ink-3" : "border-ink bg-ink text-chassis"}`}>
      <svg aria-hidden width="9" height="10" viewBox="0 0 9 10" fill="currentColor"><path d={running ? "M0 1h8v8h-8z" : "M0 0l9 5-9 5z"} /></svg>
      {running ? "Stop" : "Run"}
    </button>
  );
}

export function Section({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="border-b border-line px-3 py-2.5">
      <div className="mb-1.5 flex h-6 items-center justify-between">
        <h2 id={id} className="font-semibold text-ink">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="mb-1 grid grid-cols-[88px_1fr] items-center gap-2">
      <span className="text-ink-2">{label}</span>
      {children}
    </div>
  );
}
