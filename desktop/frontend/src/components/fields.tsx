import type { Rate } from "../types/lab";
import { NumberField, Row, Select, Toggle } from "./controls";
import type { Reading } from "./LabPage";

type NumProps = { label: string; value: number; unit?: string; min?: number; max?: number; step?: number; whole?: boolean; onChange: (value: number) => void };

/** A labelled number in the settings column. `whole` rounds, for counts. */
export function Num({ label, whole, onChange, ...rest }: NumProps) {
  return <Row label={label}><NumberField label={label} {...(whole && { step: 1 })} {...rest} onChange={(v) => onChange(whole ? Math.round(v) : v)} /></Row>;
}

export function Pick<T extends string | number>({ label, ...rest }: {
  label: string; value: T; options: readonly { value: T; label: string }[]; onChange: (value: T) => void;
}) {
  return <Row label={label}><Select label={label} {...rest} /></Row>;
}

/** A number that can be switched off. Off is sent as null. */
export function OptionalNum({ toggle, initial, value, onChange, ...rest }: Omit<NumProps, "value" | "onChange"> & {
  toggle: string; initial: number; value: number | null; onChange: (value: number | null) => void;
}) {
  return (
    <>
      <Toggle label={toggle} checked={value !== null} onChange={(on) => onChange(on ? initial : null)} />
      {value !== null && <Num {...rest} value={value} onChange={onChange} />}
    </>
  );
}

export const small = (v: number) => (v === 0 ? "0" : v >= 0.01 ? v.toFixed(4) : v.toExponential(2).replace("-", "−"));

/** An error rate is a count out of a total. With few errors the interval matters more than the value. */
export function rateReading(name: string, rate: Rate, interval: [number, number]): Reading {
  const count = `${rate.errors.toLocaleString("en-US")} errors in ${rate.total.toLocaleString("en-US")}`;
  return [name, rate.errors ? small(rate.errors / rate.total) : `< ${small(interval[1])}`, `${count}. 95 % interval: ${small(interval[0])} to ${small(interval[1])}`];
}
export const theoryReading = (name: string, value: number | null): Reading | null =>
  value === null ? null : [name, small(value), "Exact formula for white Gaussian noise alone"];
