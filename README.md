# SPECTRA

A Windows desktop workstation for digital signal processing and spectrum analysis. It works offline. Every curve and number on the screen is calculated by its own engine; nothing is drawn for decoration.

> **Status: version 0.1.0.** All thirteen workspaces, reports and the Windows program work and are tested. Not done yet: the installer works on the development computer but was not tried on a clean one, it has no code signature, and the MATLAB scripts have not been run in MATLAB. See the [roadmap](documentation/architecture/ROADMAP.md).

![The Spectrum Analyzer with six generated signals](documentation/images/analyzer.png)

## What it does

| Workspace | Purpose |
|---|---|
| Signal Generator, Spectrum Analyzer | Build signals, measure spectra, waterfall, peaks, noise floor, occupied band |
| Modulation Laboratory, Filter Designer, Channel Simulator | Constellations and eye diagrams, FIR and IIR design, echoes, fading, oscillator errors, interference |
| Signal Detection, Adaptive Filtering, Communication Receiver | Energy detector and CFAR; LMS, NLMS, RLS; a receiver that finds timing, frequency and channel by itself |
| Performance Laboratory, Experiments | Error rates, ROC, learning curves and a modulation classifier, compared with theory; stored experiments with PDF, CSV and JSON export |

SPECTRA generates its own signals. It does not read an antenna, a microphone or a recording.

## How it is built

- **Engine:** Python 3.12, NumPy, SciPy, scikit-learn, FastAPI, in `backend/`
- **Window:** Tauri 2, React, TypeScript, Plotly, in `desktop/`
- The window starts the engine as a local process. The two talk over `127.0.0.1` with a token that changes on every start. No cloud service is used.

## Install

Build the installer (below) or take `SPECTRA_0.1.0_x64-setup.exe` from whoever built it. It installs for one user and needs no administrator. It has no code signature, so Windows shows a warning first. **The first start can take one to two minutes**, probably because the virus scanner reads every new file. Later starts take a few seconds.

Experiments are stored as JSON files in `Documents/SPECTRA`.

## Run the development version

Needs Windows 11, [uv](https://docs.astral.sh/uv/) and Node.js 22 or newer.

```sh
uv sync
cd desktop/frontend
npm install
npm run dev
```

Then open http://127.0.0.1:5173.

## Test

```sh
uv run pytest                          # engine: units, integration, comparison with theory
cd desktop/frontend && npm test        # interface
node desktop/tests/window.mjs          # the built Windows program, from start to close
```

## Build the Windows program

```sh
uv run pyinstaller packaging/engine.spec --noconfirm --distpath build/engine --workpath build/pyinstaller
cd desktop && npm install && npm run installer
```

Needs Rust and either the Visual Studio C++ Build Tools or the tools that `packaging/toolchain.sh` describes. The result is in `desktop/src-tauri/target/release/bundle/nsis`.

## Research files

- [Example experiments](research/experiments/README.md) with their reports, for example the [comparison of equalisers](research/experiments/equalisers.pdf)
- [Comparison with MATLAB](research/matlab/README.md): scripts and reference data
- [Speed of the engine](research/benchmarks/README.md)

## Documentation

- [User guide](documentation/USER_GUIDE.md)
- [Theory](documentation/theory/THEORY.md) and [mathematical conventions](documentation/theory/CONVENTIONS.md)
- [Algorithms](documentation/algorithms/ALGORITHMS.md)
- [What was validated, and what was not](documentation/validation/VALIDATION.md)
- [Architecture](documentation/architecture/ARCHITECTURE.md)
