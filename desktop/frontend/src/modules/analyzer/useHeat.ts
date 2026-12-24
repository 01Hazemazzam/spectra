import { useMemo } from "react";
import { heatRange, useAnalyzer } from "../../stores/analyzer";

/** Colour range of the waterfall as power in dB: the user's choice, or fitted to what is on screen. */
export function useHeat(): [number, number] {
  const chosen = useAnalyzer((s) => s.heat);
  const waterfall = useAnalyzer((s) => s.waterfall);
  const noise = useAnalyzer((s) => (s.live?.noise_psd_db == null ? null : s.live.noise_psd_db + 10 * Math.log10(s.live.enbw_hz)));
  return useMemo(() => chosen ?? (waterfall ? heatRange(waterfall, noise) : [-100, 0]), [chosen, waterfall, noise]);
}
