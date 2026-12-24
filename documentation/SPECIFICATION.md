# SPECTRA
## MASTER SOFTWARE ENGINEERING & IMPLEMENTATION SPECIFICATION

### 1. YOUR ROLE

Act as a Principal DSP Engineer, Digital Communications Researcher, Senior Python Architect, Desktop Software Engineer, and Senior UI/UX Designer.

Your task is to design and develop SPECTRA, a professional standalone Digital Signal Processing and Spectrum Analysis Laboratory.

This must be a real engineering application capable of performing mathematical signal processing, simulating communication systems, visualizing signals, and evaluating DSP algorithms.

Do not build a generic dashboard, static visualization website, or superficial educational simulator.

The objective is to create a credible engineering workstation that could be presented to DSP engineers, communication researchers, and electronics engineering professionals.

---

### 2. PRODUCT VISION

SPECTRA is an offline-first engineering workstation that enables users to:

- Generate digital and analog signals.
- Analyze signals in the time and frequency domains.
- Examine frequency spectra and spectrograms.
- Simulate digital modulation.
- Introduce realistic communication channel impairments.
- Detect signals and interference.
- Apply digital filters and adaptive algorithms.
- Recover transmitted information.
- Compare DSP algorithms.
- Run reproducible scientific experiments.
- Export professional engineering reports.

The application must perform real computations.

Every displayed waveform, metric, spectrum, constellation, and performance graph must originate from actual numerical processing.

No fabricated data.

No decorative engineering graphs.

---

### 3. TECHNOLOGY STACK

Use the following architecture:

DESKTOP:
- Tauri 2
- React
- TypeScript
- Vite

FRONTEND:
- Tailwind CSS
- Plotly.js
- Zustand for state management
- React Router where appropriate

BACKEND:
- Python 3.12+
- FastAPI
- NumPy
- SciPy
- Pandas
- scikit-learn
- Pydantic

TESTING:
- Pytest
- Property-based testing where useful
- Numerical reference tests

BUILD:
- Tauri desktop packaging
- Python backend packaged or bundled for desktop deployment
- Offline operation
- Windows 11 support as the primary target

Do not introduce cloud dependencies, paid APIs, or external services.

Tauri must communicate with the local Python DSP service through a secure, localhost-only interface or a clearly documented alternative.

Implement proper process startup, shutdown, health checks, and error handling.

Do not assume that a browser frontend and a desktop executable automatically solve backend packaging.

---

### 4. CORE DSP ENGINE

Develop a modular, independently testable DSP engine.

#### A. SIGNAL GENERATION

Implement:
- Sine wave
- Cosine wave
- Square wave
- Triangle wave
- Sawtooth wave
- Chirp signal
- Impulse signal
- Gaussian noise
- Custom composite signals

Configurable parameters:
- Sampling frequency
- Signal frequency
- Amplitude
- Phase
- Duration
- Number of samples
- Signal-to-noise ratio

Support complex baseband signals using I/Q representation.

#### B. DIGITAL MODULATION

Implement:
- BPSK
- QPSK
- 8PSK
- 16-QAM
- 64-QAM
- ASK
- FSK

Requirements:
- Gray coding.
- Symbol mapping and demapping.
- Bitstream generation.
- Symbol rate configuration.
- Samples per symbol.
- Root Raised Cosine pulse shaping.
- Constellation normalization.

Display actual transmitted symbols and recovered symbols.

#### C. SPECTRUM ANALYSIS

Implement:
- FFT and IFFT.
- Power spectrum.
- Power Spectral Density.
- Welch PSD estimation.
- STFT.
- Spectrogram.
- Peak frequency detection.
- Bandwidth estimation.
- Frequency resolution.
- Windowing functions.

Window functions:
- Rectangular
- Hann
- Hamming
- Blackman
- Kaiser

Include correct frequency axes, FFT normalization, and spectral scaling.

#### D. DIGITAL FILTER DESIGN

Implement:
- FIR filters.
- IIR filters.
- Low-pass filters.
- High-pass filters.
- Band-pass filters.
- Band-stop filters.
- Notch filters.

Support:
- Butterworth.
- Chebyshev Type I.
- Chebyshev Type II.
- Elliptic filters.
- Window-based FIR design.

Display:
- Impulse response.
- Step response.
- Frequency response.
- Magnitude response.
- Phase response.
- Group delay.
- Pole-zero diagram where applicable.

Allow interactive parameter configuration.

#### E. CHANNEL SIMULATION

Implement:
- AWGN.
- Rayleigh fading.
- Rician fading.
- Multipath propagation.
- Carrier frequency offset.
- Phase offset.
- Phase noise.
- Timing offset.
- Narrowband interference.
- Broadband interference.
- Impulsive noise.

Ensure correct channel normalization and noise power calculations.

#### F. SIGNAL DETECTION

Implement:
- Energy detection.
- CFAR detection.
- Adaptive noise-floor estimation.
- Frequency occupancy detection.

Measure:
- Probability of detection.
- Probability of false alarm.
- ROC curves.
- Detection thresholds.

#### G. ADAPTIVE FILTERING

Implement:
- LMS.
- NLMS.
- RLS.
- Wiener filtering.
- Adaptive notch filtering.

Show:
- Input signal.
- Output signal.
- Error signal.
- Filter coefficients.
- Convergence.
- Residual MSE.

Support reference-input noise cancellation and clearly distinguish it from single-channel adaptive filtering.

#### H. DIGITAL COMMUNICATION RECEIVER

Build an actual end-to-end communication chain:

1. Random bit generation.
2. Modulation.
3. Pulse shaping.
4. Channel simulation.
5. Matched filtering.
6. Timing recovery.
7. Carrier synchronization.
8. Channel estimation.
9. Equalization.
10. Demodulation.
11. Bit recovery.

Implement ZF and MMSE equalization.

The receiver must recover real transmitted data, not simply generate simulated BER values.

---

### 5. PERFORMANCE ANALYSIS

Implement accurate calculations for:

- BER.
- SER.
- SNR.
- SINR.
- EVM.
- MSE.
- Processing time.
- Filter convergence.
- Detection probability.
- False alarm probability.
- Classification accuracy.

Create:
- BER versus SNR.
- SER versus SNR.
- EVM versus SNR.
- ROC curves.
- MSE convergence curves.
- Algorithm comparison charts.

Include theoretical reference calculations wherever established analytical expressions exist.

Support Monte Carlo simulations.

Record random seeds, simulation parameters, and execution conditions.

---

### 6. APPLICATION DESIGN

Create a premium desktop engineering workstation.

DESIGN DIRECTION:

- Professional scientific instrument aesthetic.
- Dark graphite interface.
- Carefully controlled accent colors.
- High information density without clutter.
- Excellent typography.
- Precision-oriented controls.
- Smooth and restrained animations.
- Responsive engineering plots.
- Consistent spacing and visual hierarchy.

Avoid:
- Generic SaaS dashboard templates.
- Excessive gradients.
- Glassmorphism everywhere.
- Oversized decorative cards.
- Unnecessary animations.
- Fake terminal interfaces.
- AI-generated decorative data.

The application must feel like a real engineering instrument.

#### MAIN APPLICATION LAYOUT

LEFT SIDEBAR:

- Overview
- Signal Generator
- Spectrum Analyzer
- Modulation Laboratory
- Filter Designer
- Channel Simulator
- Signal Detection
- Adaptive Filtering
- Communication Receiver
- Performance Laboratory
- Experiments
- Documentation
- Settings

TOP BAR:

- Current workspace.
- Simulation status.
- Sampling frequency.
- Active experiment.
- Backend connection status.
- Theme controls.

MAIN WORKSPACE:

Each module must have its own dedicated engineering interface.

---

### 7. SPECTRUM ANALYZER — PRIMARY FEATURE

Make this the flagship module.

Create a high-quality spectrum analyzer similar in interaction quality to professional RF engineering software.

Display:

1. Frequency spectrum.
2. Power spectral density.
3. Waterfall spectrogram.
4. Peak frequency markers.
5. Signal bandwidth.
6. Noise floor.
7. Signal power.
8. Frequency resolution.

Interactive controls:
- FFT size.
- Window type.
- Sampling rate.
- Frequency span.
- Center frequency.
- Amplitude scale.
- Averaging.
- Zoom.
- Pan.
- Peak detection.
- Cursor measurements.

Support:
- Linear scale.
- dB scale.
- Configurable frequency ranges.
- Multiple signal overlays.
- Exporting measurement data.

The spectrum must update from real DSP computations.

Use efficient rendering and avoid unnecessary full-application rerenders.

---

### 8. SIGNAL VISUALIZATION SYSTEM

Implement reusable visualization components.

Required visualizations:

- Time-domain waveform.
- Frequency-domain spectrum.
- Waterfall spectrogram.
- I/Q waveform.
- Constellation diagram.
- Eye diagram.
- Impulse response.
- Frequency response.
- Phase response.
- Group delay.
- Pole-zero plot.
- BER curve.
- ROC curve.
- Adaptive convergence plot.

Every visualization must include:
- Axis labels.
- Engineering units.
- Legends.
- Tooltips.
- Zoom.
- Pan.
- Export capability where appropriate.

Ensure visualizations use the actual outputs of the DSP engine.

---

### 9. EXPERIMENT MANAGEMENT

Build a scientific experiment management system.

Users must be able to:

- Create experiments.
- Configure parameters.
- Run simulations.
- Compare algorithms.
- Save configurations.
- Reload previous experiments.
- Export results.

Store:
- Experiment ID.
- Algorithm.
- Parameters.
- Random seed.
- Channel conditions.
- Metrics.
- Execution time.
- Software version.

Support CSV and JSON export.

Generate professional PDF experiment reports containing:
- Experimental methodology.
- Mathematical assumptions.
- Configuration.
- Results.
- Visualizations.
- Performance comparisons.
- Limitations.

---

### 10. MATLAB VALIDATION COMPATIBILITY

Although SPECTRA is an independent application, design the mathematical engine so that its results can be independently reproduced in MATLAB.

Provide:
- CSV exports of signal arrays.
- JSON experiment configurations.
- Documented mathematical conventions.
- Reference test datasets.
- MATLAB validation scripts for selected algorithms.

Never make MATLAB a runtime dependency.

---

### 11. PERFORMANCE ENGINEERING

The application must remain responsive during large simulations.

Requirements:
- Vectorized NumPy operations.
- Efficient array handling.
- Background simulation execution.
- Progress tracking.
- Simulation cancellation.
- Memory management.
- Configurable maximum sample counts.
- Proper exception handling.
- Efficient Plotly updates.

Do not send unnecessarily large arrays through the API.

Use appropriate downsampling for visualization without changing the underlying scientific calculations.

---

### 12. SCIENTIFIC VALIDATION

Write automated tests for all major modules.

Mandatory validation:
- FFT frequency accuracy.
- PSD estimation.
- Filter frequency response.
- Modulation round-trip.
- AWGN variance.
- Theoretical BPSK BER comparison.
- Theoretical QPSK BER comparison.
- Channel behavior.
- Energy detector ROC.
- CFAR behavior.
- Adaptive filter convergence.
- Equalizer performance.
- Receiver bit recovery.
- Reproducibility.

Document tolerances and theoretical assumptions.

Never report a successful scientific validation unless the tests actually pass.

---

### 13. PROJECT STRUCTURE

Use a modular architecture.

spectra/
  desktop/
    src-tauri/
    frontend/
      src/
        components/
        layouts/
        modules/
        visualizations/
        services/
        stores/
        types/

  backend/
    spectra/
      api/
      core/
      signals/
      modulation/
      spectrum/
      filters/
      channels/
      detection/
      adaptive/
      receiver/
      metrics/
      experiments/
      reporting/

    tests/
      unit/
      integration/
      validation/

  research/
    matlab/
    reference_data/
    experiments/
    benchmarks/

  documentation/
    architecture/
    theory/
    algorithms/
    validation/

  scripts/
  README.md
  pyproject.toml

Adapt the structure as needed while preserving separation of concerns.

---

### 14. DEVELOPMENT STRATEGY

Do not attempt to build the entire application in one uncontrolled pass.

PHASE 1 — Architecture and foundations
- Inspect the environment.
- Create repository structure.
- Establish mathematical conventions.
- Build the Python DSP engine.
- Implement signal generation.
- Create initial tests.

PHASE 2 — Spectrum analyzer
- FFT.
- PSD.
- Welch.
- STFT.
- Spectrogram.
- Windowing.
- Peak detection.

PHASE 3 — Signal and filter laboratory
- Signal generation.
- FIR and IIR design.
- Frequency response.
- Group delay.
- Pole-zero visualization.

PHASE 4 — Digital communication
- Modulation.
- Demodulation.
- Pulse shaping.
- Channel simulation.
- BER analysis.

PHASE 5 — Advanced DSP
- Signal detection.
- CFAR.
- Adaptive filtering.
- Modulation classification.
- Interference mitigation.

PHASE 6 — Communication receiver
- Synchronization.
- Channel estimation.
- Equalization.
- Data recovery.

PHASE 7 — Desktop frontend
- Tauri integration.
- React workspaces.
- Scientific visualizations.
- Desktop lifecycle management.

PHASE 8 — Research and validation
- Monte Carlo experiments.
- MATLAB reference comparisons.
- Performance benchmarking.
- Reports.

PHASE 9 — Production readiness
- Full testing.
- Packaging.
- Installation instructions.
- Error handling.
- Documentation.
- Final application verification.

---

### 15. FINAL DELIVERABLES

Deliver:

1. Fully functional Windows desktop application.
2. Complete Python DSP engine.
3. Interactive spectrum analyzer.
4. Signal generator.
5. Modulation laboratory.
6. Filter design laboratory.
7. Channel simulator.
8. Signal detection engine.
9. Adaptive filtering engine.
10. Digital communication receiver.
11. Performance benchmarking laboratory.
12. Experiment manager.
13. PDF and CSV exports.
14. MATLAB validation scripts.
15. Automated test suite.
16. Professional documentation.
17. Application installer or executable distribution.
18. Engineering demonstration scenarios.

---

### 16. EXECUTION RULES

Start by inspecting the actual development environment.

Do not assume dependencies or software are installed.

Before implementation, deliver:

1. Architecture document.
2. Mathematical conventions document.
3. Detailed implementation roadmap.
4. Dependency assessment.
5. Initial test strategy.

Then begin implementation.

Complete each phase with tests and verification before moving to the next.

Do not sacrifice mathematical correctness for visual appearance.

Do not create placeholder functionality and label it complete.

Do not silently remove requirements.

Do not stop after generating a plan. Continue implementing the project incrementally, reporting actual completed work and test results.

FINAL OBJECTIVE:

Deliver SPECTRA as a professional, standalone digital signal processing workstation demonstrating genuine expertise in Digital Signal Processing, Electronics, and Communication Engineering.

The final product must be technically defensible, scientifically validated, visually exceptional, and suitable for a serious engineering portfolio.
