import { Fragment, type ReactNode } from "react";
import { Button, NumberField } from "../../components/controls";
import { decibel, si } from "../../services/units";
import { cursorLevel, offsetDb, useAnalyzer } from "../../stores/analyzer";

/** Three groups on one 18 px row grid; room for the default six peaks. */
const HEIGHT = "h-[148px] shrink-0 border-t border-line";

export function Readings() {
  const live = useAnalyzer((s) => s.live);
  const quantity = useAnalyzer((s) => s.quantity);
  if (!live) return <div className={HEIGHT} />;
  const step = live.bin_width / 20;
  return (
    <div className={`${HEIGHT} grid grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1.15fr)] divide-x divide-line py-2 leading-[18px]`}>
      <div className="overflow-y-auto px-3">
        <table className="w-full">
          <thead>
            <tr className="text-ink-2">
              <th className="w-10 text-left font-semibold text-ink">Peak</th>
              <th className="text-right font-medium">Frequency</th>
              <th className="text-right font-medium">Power</th>
              <th className="text-right font-medium">Over noise</th>
            </tr>
          </thead>
          <tbody className="reading">
            {live.peaks.map((p, i) => (
              <tr key={i}>
                <td className="text-ink-2">{i + 1}</td>
                <td className="text-right">{si(p.frequency, "Hz", step)}</td>
                <td className="text-right">{decibel(p.level_db, 2)} dB</td>
                <td className="text-right">{decibel(p.snr_db)} dB</td>
              </tr>
            ))}
            {live.peaks.length === 0 && (
              <tr><td colSpan={4} className="font-label text-[14px] text-ink-2">No peak above the threshold. Lower it in Markers.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="px-3">
        <h2 className="font-semibold">Span</h2>
        <dl className="grid grid-cols-[1fr_auto] gap-x-3">
          <Reading name="Total power">{decibel(live.span_power_db, 2)} dB</Reading>
          <Reading name="Noise density">{live.noise_psd_db === null ? "–" : `${decibel(live.noise_psd_db)} dB/Hz`}</Reading>
          <Reading name="Occupied bandwidth">{live.occupied ? si(live.occupied.width, "Hz", live.bin_width) : "–"}</Reading>
          <Reading name="Record length">{si(live.record_seconds, "s", undefined, 3)}</Reading>
          <Reading name="Bin spacing">{si(live.bin_width, "Hz")}</Reading>
        </dl>
      </div>

      <Cursors unit={quantity === "density" ? "dB/Hz" : "dB"} offset={offsetDb(quantity, live.enbw_hz)} />
    </div>
  );
}

function Cursors({ unit, offset }: { unit: string; offset: number }) {
  const live = useAnalyzer((s) => s.live)!;
  const cursors = useAnalyzer((s) => s.cursors);
  const setCursor = useAnalyzer((s) => s.setCursor);
  const step = live.bin_width / 20;
  const read = (f: number | null) => {
    const level = f === null ? null : cursorLevel(live, f);
    return level === null ? null : level + offset;
  };
  const [a, b] = [read(cursors.a), read(cursors.b)];
  const none = cursors.a === null && cursors.b === null;
  return (
    <div className="px-3">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">Cursors</h2>
        {!none && <Button onClick={() => { setCursor("a", null); setCursor("b", null); }}>Remove</Button>}
      </div>
      <div className="mt-1 grid grid-cols-[auto_1fr_auto] items-center gap-x-2 gap-y-1">
        {(["a", "b"] as const).map((which) => {
          const name = which.toUpperCase();
          const f = cursors[which];
          const level = read(f);
          return (
            <Fragment key={which}>
              <span className="text-ink-2">{name}</span>
              {f === null ? (
                <span className="col-span-2 justify-self-end">
                  <Button label={`Place cursor ${name}`}
                    onClick={() => setCursor(which, live.peaks[which === "a" ? 0 : 1]?.frequency ?? (live.low + live.high) / 2)}>
                    Place
                  </Button>
                </span>
              ) : (
                <>
                  <span className="justify-self-end">
                    <NumberField look="bezel" wide={14} label={`Cursor ${name} frequency`} value={f} unit="Hz" step={live.bin_width}
                      format={(v) => si(v, "Hz", step)} onChange={(v) => setCursor(which, v)} />
                  </span>
                  <Level>{level === null ? "off screen" : `${decibel(level, 2)} ${unit}`}</Level>
                </>
              )}
            </Fragment>
          );
        })}
        {none ? (
          <p className="col-span-3 text-ink-3">Or click the spectrum for A, Shift-click for B.</p>
        ) : (
          <>
            <span className="text-ink-2">B − A</span>
            <span className="reading justify-self-end pr-2 text-[13px]">
              {cursors.a !== null && cursors.b !== null ? si(cursors.b - cursors.a, "Hz", step) : "–"}
            </span>
            <Level>{a !== null && b !== null ? `${decibel(b - a, 2)} dB` : "–"}</Level>
          </>
        )}
      </div>
    </div>
  );
}

const Level = ({ children }: { children: ReactNode }) => <span className="reading w-[92px] text-right">{children}</span>;

function Reading({ name, children }: { name: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-ink-2">{name}</dt>
      <dd className="reading text-right whitespace-nowrap">{children}</dd>
    </>
  );
}
