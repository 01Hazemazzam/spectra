# Stored example experiments

The nine examples of the Performance Laboratory with their real results, made on the development computer. Each one is a record (`.json`) and its report (`.pdf`).

- **Look at them in SPECTRA:** Experiments, *Import*, choose the `.json` file.
- **Make them again:** `uv run python scripts/run_examples.py`, about four minutes with two worker processes. The seeds are stored, so the numbers come out the same. Only the computing times differ.

| File | Question |
|---|---|
| `modulations` | Error rates of BPSK, QPSK, 16-QAM and 64-QAM in noise |
| `fading` | What Rayleigh and Rician fading cost |
| `fsk` | FSK with and without knowledge of the phase |
| `equalisers` | Complete receiver on a two-path channel: no equaliser, zero forcing, MMSE |
| `phase` | Complete receiver with an unsteady oscillator: no tracking, pilots, decisions |
| `energy` | Energy detector and observation time |
| `cfar` | Four CFAR detectors |
| `convergence` | LMS, NLMS and RLS with white and coloured input |
| `classifier` | Modulation classifier and signal length |

`documentation/validation/VALIDATION.md` says what was checked against theory and what was not.
