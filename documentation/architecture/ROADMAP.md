# Roadmap and requirement checklist

A box is ticked only when the code exists **and** its tests pass.

## Phase 1: foundations
- [x] Repository, environment, lock file, five planning documents
- [x] Core types, validation, random-number policy, sample-count limit
- [x] Generators: sine, cosine, square, triangle, sawtooth, chirp, impulse, Gaussian noise, composite; real and I/Q
- [x] Tests

## Phase 2: spectrum analysis
- [x] FFT/IFFT, power spectrum, PSD, Welch, STFT, spectrogram
- [x] Rectangular, Hann, Hamming, Blackman, Kaiser
- [x] Peaks, noise floor, bandwidth, resolution, signal power
- [x] Tests

## Phase 3: filters
- [x] Window FIR and Butterworth, Chebyshev I/II, elliptic; low, high, band-pass, band-stop, notch
- [x] Impulse, step, magnitude, phase, group delay, poles and zeros
- [x] Tests

## Phase 4: digital communication
- [x] BPSK, QPSK, 8PSK, 16-QAM, 64-QAM, ASK, FSK; Gray maps, demapping, RRC, eye diagram data
- [x] AWGN, Rayleigh, Rician, multipath, CFO, phase offset, phase noise, timing offset, narrowband, broadband and impulsive interference
- [x] BER, SER, EVM, MSE, SNR, SINR; exact reference curves
- [x] Tests

## Phase 5: advanced DSP
- [x] Energy detection, CFAR, adaptive noise floor, frequency occupancy, ROC
- [x] LMS, NLMS, RLS, Wiener, adaptive notch; reference and single-channel modes
- [x] Modulation classification with accuracy measured on unseen data
- [x] Interference mitigation
- [x] Tests

## Phase 6: receiver
- [x] Frame and preamble, detection, coarse frequency correction
- [x] Matched filter, timing recovery, carrier recovery, channel estimation, ZF and MMSE equalisers, bit recovery
- [x] Tests, including "the receiver never sees the answer"

## Phase 7: desktop application
- [x] API foundation: token, errors, display reduction, background jobs with progress, partial curves and cancel
- [x] API for the laboratories (`/labs/<name>`): plots with units, zoom into full data, CSV of every point
- [x] API for settings, experiments and the trained classifier
- [x] Packaged engine: starts, runs studies in worker processes, stops, leaves nothing behind (same tests as the source: set `SPECTRA_ENGINE_EXE`)
- [x] Tauri window that starts, restarts and stops the packaged engine; nothing stays behind after closing, a crash or a kill during a study (`node desktop/tests/window.mjs`)
- [ ] Design approved by the owner (reviewed twice by a fresh reviewer; pictures sent, no answer yet)
- [x] All 13 workspaces
- [x] Top bar: workspace, status, sampling rate, experiment, engine state, theme
- [x] Analyzer: spans, centre, scale, averaging, zoom, pan, markers, cursors, overlays, linear/dB, CSV and image export
- [x] 14 kinds of plot with units, legends, reading under the pointer, zoom, pan, export

## Phase 8: research and validation
- [x] Monte Carlo experiments: BER, SER, EVM vs SNR, ROC, convergence, classifier accuracy, algorithm comparison
- [x] Experiment store: create, run, save, reload, compare; seed, parameters, version, time
- [x] CSV, JSON, PDF reports
- [x] MATLAB scripts and reference data sets, checked for syntax and formulas
- [ ] MATLAB scripts run in MATLAB
- [x] Benchmarks

## Phase 9: production
- [x] Full test run, error handling, Windows program tested from start to close
- [x] Installer built (no code signature)
- [x] Installer run on the development computer; the installed program passes the window test
- [ ] Install check on a clean computer
- [x] User guide, theory notes, demonstration scenarios
- [ ] Final verification in the installed program

## Known deviations from the specification
- **Receiver order:** a coarse frequency correction runs *before* the matched filter. With a large offset the matched filter would cut away part of the signal. Fine carrier recovery stays where the specification puts it.
- **ASK** is unipolar. The specification does not say which kind; bipolar 2-ASK would be the same as BPSK.
