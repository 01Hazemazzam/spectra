/** Every modulation the engine knows. FSK has no constellation. */
export const SCHEMES = [
  { value: "bpsk", label: "BPSK" }, { value: "qpsk", label: "QPSK" }, { value: "8psk", label: "8PSK" },
  { value: "16qam", label: "16-QAM" }, { value: "64qam", label: "64-QAM" }, { value: "2ask", label: "2-ASK" }, { value: "4ask", label: "4-ASK" },
  { value: "2fsk", label: "2-FSK" }, { value: "4fsk", label: "4-FSK" },
] as const;
export const isFsk = (scheme: string): boolean => scheme.endsWith("fsk");
export const LINEAR_SCHEMES = SCHEMES.filter((s) => !isFsk(s.value));
export const schemeName = (scheme: string): string => SCHEMES.find((s) => s.value === scheme)?.label ?? scheme;
export const WINDOWS = [
  { value: "rectangular", label: "Rectangular" }, { value: "hann", label: "Hann" }, { value: "hamming", label: "Hamming" },
  { value: "blackman", label: "Blackman" }, { value: "kaiser", label: "Kaiser" },
] as const;
