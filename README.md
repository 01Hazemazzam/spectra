# SPECTRA

A Windows desktop workstation for digital signal processing and spectrum analysis. It works offline. Every curve and number on the screen is calculated by its own engine; nothing is drawn for decoration.

> **Status: in development.** The engine and all thirteen workspaces work in the development version. The installer and the MATLAB comparison are not finished. See the [roadmap](documentation/architecture/ROADMAP.md).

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
```

## Documentation

- [User guide](documentation/USER_GUIDE.md)
- [Theory](documentation/theory/THEORY.md) and [mathematical conventions](documentation/theory/CONVENTIONS.md)
- [Algorithms](documentation/algorithms/ALGORITHMS.md)
- [What was validated, and what was not](documentation/validation/VALIDATION.md)
- [Architecture](documentation/architecture/ARCHITECTURE.md)
