# How fast the engine is

Written by `uv run python scripts/benchmark.py` on
2026-12-24 with SPECTRA 0.1.0. Median of nine runs in one process with
one thread. Other programs were open on the computer, so the numbers are a guide, not a record.

| Calculation | Time (ms) |
|---|---:|
| One sweep of the Spectrum Analyzer: noise and two modulated carriers | 13.9 |
| Welch spectrum, 1 000 000 I/Q samples, segments of 4096 | 60.1 |
| Spectrogram, 1 000 000 I/Q samples, segments of 1024 | 68.3 |
| FIR filter with 101 coefficients, 1 000 000 samples | 28.7 |
| Butterworth filter of order 8, 1 000 000 samples | 9.67 |
| 16-QAM: map, add noise, decide 1 000 000 bits | 34.2 |
| Cell-averaging CFAR, 1 000 000 cells | 54.5 |
| LMS with 16 coefficients, 20 000 samples | 71.1 |
| RLS with 16 coefficients, 20 000 samples | 357 |
| One frame through transmitter, channel and receiver, first settings | 104 |

Measured on:

- spectra: 0.1.0
- python: 3.12.14
- numpy: 2.5.5
- scipy: 1.18.1
- system: Windows-11-10.0.26200-SP0
- processor: Intel64 Family 6 Model 141 Stepping 1, GenuineIntel
- processor threads: 16
