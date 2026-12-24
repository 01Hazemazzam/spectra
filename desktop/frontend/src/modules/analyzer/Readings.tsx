import { decibel, si } from "../../services/units";
import { levelAt, offsetDb, useAnalyzer } from "../../stores/analyzer";

const head = "pb-1 text-left font-medium text-ink-3";

export function Readings() {
  const live = useAnalyzer((s) => s.live);
  const cursors = useAnalyzer((s) => s.cursors);
  const setCursor = useAnalyzer((s) => s.setCursor);
  const quantity = useAnalyzer((s) => s.quantity);
  if (!live) return <div className="h-[128px] shrink-0 border-t border-line" />;
  const unit = quantity === "density" ? "dB/Hz" : "dB";
  const offset = offsetDb(quantity, live.enbw_hz);
  const step = live.bin_width / 20;
  const at = (f: number | null) => {
    const level = f === null ? null : levelAt(live, f);
    return level === null ? null : level + offset;
  };
  const [a, b] = [at(cursors.a), at(cursors.b)];
  const both = cursors.a !== null && cursors.b !== null && a !== null && b !== null;

  return (
    <div className="grid h-[128px] shrink-0 grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)_minmax(0,1.1fr)] gap-5 overflow-y-auto border-t border-line px-3 py-1.5">
      <table className="w-full self-start">
        <thead>
          <tr>
            <th className={`${head} w-7`}>Peak</th>
            <th className={`${head} text-right`}>Frequency</th>
            <th className={`${head} text-right`}>Power (dB)</th>
            <th className={`${head} text-right`}>Over noise (dB)</th>
          </tr>
        </thead>
        <tbody className="reading">
          {live.peaks.map((p, i) => (
            <tr key={i} className="leading-[16px]">
              <td className="text-ink-2">{i + 1}</td>
              <td className="text-right">{si(p.frequency, "Hz", step)}</td>
              <td className="text-right">{decibel(p.level_db, 2)}</td>
              <td className="text-right">{decibel(p.snr_db)}</td>
            </tr>
          ))}
          {live.peaks.length === 0 && (
            <tr><td colSpan={4} className="font-label text-[13px] text-ink-2">No peak above the threshold. Lower it in Markers.</td></tr>
          )}
        </tbody>
      </table>

      <dl className="grid grid-cols-[1fr_auto] content-start gap-x-3">
        <Reading name="Power in span" value={`${decibel(live.span_power_db, 2)} dB`} />
        <Reading name="Noise density" value={live.noise_psd_db === null ? "–" : `${decibel(live.noise_psd_db)} dB/Hz`} />
        <Reading name="Occupied bandwidth" value={live.occupied ? si(live.occupied.width, "Hz", live.bin_width) : "–"} />
        <Reading name="Resolution (ENBW)" value={si(live.enbw_hz, "Hz")} />
        <Reading name="Bin spacing" value={si(live.bin_width, "Hz")} />
      </dl>

      <div>
        <dl className="grid grid-cols-[1fr_auto] content-start gap-x-3">
          <Reading name="Cursor A" value={cursors.a === null ? "–" : `${si(cursors.a, "Hz", live.bin_width)}, ${a === null ? "off screen" : `${decibel(a)} ${unit}`}`} />
          <Reading name="Cursor B" value={cursors.b === null ? "–" : `${si(cursors.b, "Hz", live.bin_width)}, ${b === null ? "off screen" : `${decibel(b)} ${unit}`}`} />
          <Reading name="B − A" value={both ? `${si(cursors.b! - cursors.a!, "Hz", live.bin_width)}, ${decibel(b! - a!)} dB` : "–"} />
        </dl>
        {cursors.a === null && cursors.b === null ? (
          <p className="mt-1 text-ink-3">Click the spectrum to place A, Shift-click to place B.</p>
        ) : (
          <button type="button" className="mt-1 text-ink-2 underline underline-offset-2 hover:text-ink"
            onClick={() => { setCursor("a", null); setCursor("b", null); }}>
            Remove cursors
          </button>
        )}
      </div>
    </div>
  );
}

function Reading({ name, value }: { name: string; value: string }) {
  return (
    <>
      <dt className="text-ink-2">{name}</dt>
      <dd className="reading text-right leading-[17.5px] whitespace-nowrap">{value}</dd>
    </>
  );
}
