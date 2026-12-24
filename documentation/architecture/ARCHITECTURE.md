# Architecture

```
┌───────────────── SPECTRA.exe (Tauri 2, Rust) ─────────────────┐
│  WebView2: React + TypeScript + Zustand + Plotly              │
│        │ HTTP, 127.0.0.1:<random port>, token                 │
└────────┼──────────────────────────────────────────────────────┘
         ▼
  spectra-engine.exe (PyInstaller, one folder)
    api/          FastAPI: validation, jobs, downsampling. No maths.
    experiments/  plans, records, storage, Monte Carlo runner
    reporting/    PDF, CSV, JSON
    ─────────────────────────────────────────────
    signals modulation spectrum filters channels
    detection adaptive receiver metrics            pure NumPy/SciPy
    core/         types, validation, random numbers
```

## Rules

1. The DSP packages never import FastAPI or anything from `api/`. They run from a script or a notebook.
2. The API layer is the only place where data is reduced for display: min/max pairs for waveforms, peak-preserving for spectra. Metrics and exports always use the full data.
3. `receiver.receive()` gets samples, the receiver configuration and the known preamble. It never sees the transmitted bits, the true frequency offset, the delay or the channel. BER is computed outside it.
4. Every result carries its seed, parameters and engine version.

## Process life cycle

- **Start:** Tauri picks a random token, starts the engine from its resources folder with the token in the environment, and reads the chosen port from the first line of the engine's stdout.
- **Health:** the UI polls `/health`. Three missed answers → "engine offline" and a restart button. The UI stays usable for saved results.
- **Stop:** Tauri asks the engine to shut down, then kills it after 3 s. The engine also watches its parent's process id and exits if the parent disappears, so a crash of the window leaves nothing running.
- **One folder, not one file:** a one-file PyInstaller build starts a second process that can survive when the first is killed. It also unpacks on every start.

## Local security

- Bound to `127.0.0.1` only, on a port chosen by the OS.
- Every request needs the per-launch token. A web page in the user's browser cannot read or guess it.
- CORS allows only the Tauri origin (and the Vite dev server in development).
- File exports go through the native save dialog; the API never writes to a path sent by a client outside the workspace folder.

## Long jobs

- Simulations run in worker processes, one BLAS thread each, so the API stays responsive.
- Work is cut in chunks. Between chunks the job reports progress and checks for cancellation.
- Results stream over HTTP as one JSON line per update: a BER curve fills in while it runs. A WebSocket would need the token in its address, where it could end up in logs.
- Sample counts are capped by a setting (default 5 million per run). Above it the request is refused with a clear message.

## Storage

Workspace folder `Documents/SPECTRA/`: one JSON file per experiment. It holds settings, seed, results and versions. Signals are not stored: they are computed again from settings and seed. Plain files are easy to back up, compare and load in MATLAB.
