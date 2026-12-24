# Roadmap and requirement checklist

A box is ticked only when the code exists **and** its tests pass.

## Phase 1: foundations
- [ ] Repository, environment, lock file, five planning documents
- [ ] Core types, validation, random-number policy, sample-count limit
- [ ] Generators: sine, cosine, square, triangle, sawtooth, chirp, impulse, Gaussian noise, composite; real and I/Q
- [ ] Tests

## Phase 2: spectrum analysis
- [ ] FFT/IFFT, power spectrum, PSD, Welch, STFT, spectrogram
- [ ] Rectangular, Hann, Hamming, Blackman, Kaiser
- [ ] Peaks, noise floor, bandwidth, resolution, signal power
- [ ] Tests

## Phase 3: filters
- [ ] Window FIR and Butterworth, Chebyshev I/II, elliptic; low, high, band-pass, band-stop, notch
- [ ] Impulse, step, magnitude, phase, group delay, poles and zeros
- [ ] Tests

## Phase 4: digital communication
- [ ] BPSK, QPSK, 8PSK, 16-QAM, 64-QAM, ASK, FSK; Gray maps, demapping, RRC, eye diagram data
- [ ] AWGN, Rayleigh, Rician, multipath, CFO, phase offset, phase noise, timing offset, narrowband, broadband and impulsive interference
- [ ] BER, SER, EVM, MSE, SNR, SINR; exact reference curves
- [ ] Tests

## Phase 5: advanced DSP
- [ ] Energy detection, CFAR, adaptive noise floor, frequency occupancy, ROC
- [ ] LMS, NLMS, RLS, Wiener, adaptive notch; reference and single-channel modes
- [ ] Modulation classification with accuracy measured on unseen data
- [ ] Interference mitigation
- [ ] Tests

## Phase 6: receiver
- [ ] Frame and preamble, detection, coarse frequency correction
- [ ] Matched filter, timing recovery, carrier recovery, channel estimation, ZF and MMSE equalisers, bit recovery
- [ ] Tests, including "the receiver never sees the answer"

## Phase 7: desktop application
- [ ] API, jobs, progress, cancel, downsampling
- [ ] Minimal Tauri + packaged engine start/stop proof
- [ ] Spectrum Analyzer design approved from a mockup
- [ ] 13 workspaces: Overview, Signal Generator, Spectrum Analyzer, Modulation, Filter Designer, Channel Simulator, Signal Detection, Adaptive Filtering, Receiver, Performance, Experiments, Documentation, Settings
- [ ] Top bar: workspace, status, sampling rate, experiment, engine state, theme
- [ ] Analyzer: spans, centre, scale, averaging, zoom, pan, markers, cursors, overlays, linear/dB, data export
- [ ] 14 reusable plots with units, legends, tooltips, export

## Phase 8: research and validation
- [ ] Monte Carlo experiments: BER, SER, EVM vs SNR, ROC, convergence, algorithm comparison
- [ ] Experiment store: create, run, save, reload, compare; seed, parameters, version, time
- [ ] CSV, JSON, PDF reports
- [ ] MATLAB scripts and reference data sets
- [ ] Benchmarks

## Phase 9: production
- [ ] Full test run, installer, clean install check, error handling
- [ ] User guide, theory notes, demonstration scenarios
- [ ] Final verification in the installed program

## Known deviations from the specification
- **Receiver order:** a coarse frequency correction runs *before* the matched filter. With a large offset the matched filter would cut away part of the signal. Fine carrier recovery stays where the specification puts it.
- **ASK** is unipolar. The specification does not say which kind; bipolar 2-ASK would be the same as BPSK.
