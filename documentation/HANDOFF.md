# Handoff: where the project stands

Updated at the end of every phase. Read this first, then `theory/CONVENTIONS.md`.

- Branch: `build/engine`. `main` has only the planning documents.
- Run the tests: `uv run pytest`. Lint: `uv run ruff check backend`.
- Phases 1–6 (the whole DSP engine) are written and tested. Phase 7 has started: the local API,
  background jobs and the Spectrum Analyzer screen work. The other 12 workspaces, the experiment
  store, reports, the desktop shell and the installer do not exist yet.
- See it: `cd desktop/frontend && npm run dev`, then http://127.0.0.1:5173. This starts the engine too.

## Memory: read this before starting processes

`spectra/__init__.py` limits OpenBLAS to one thread **before NumPy loads**. Without that every
process reserves more than 1 GB, and 12 workers brought down other programs on the development
computer (2026-12-24). Import `spectra` before `numpy` in every entry point and script. A test
(`test_processes_stay_small`) guards it. Tests use two workers (`--workers 2`).

## Map of the engine (`backend/spectra`)

| Package | Entry points |
|---|---|
| `signals` | `SignalSpec`, `generate` |
| `spectrum` | `welch`, `periodogram`, `spectrogram`, `zoom_band`, `find_peaks`, `noise_floor` |
| `filters` | `FilterSpec`, `design`, `analyze`, `apply_filter` |
| `modulation` | `get_constellation`, `shape_pulses`, `matched_filter`, `fsk_modulate`, `eye_traces` |
| `channels` | `ChannelSpec`, `apply_channel` |
| `metrics` | `ber_awgn`, `ber_fading`, `evm`, `sinr`, `ErrorCount` |
| `detection` | `energy_detect`, `cfar`, `adaptive_noise_floor`, `occupancy` |
| `adaptive` | `adapt`, `cancel_noise`, `enhance_lines`, `adaptive_notch`, `wiener_fir`, mitigation |
| `classification` | `ClassifierSpec`, `train_classifier` |
| `receiver` | `transmit`, `receive`, `ReceiverConfig` |
| `experiments` | `run_ber`, `run_roc`, `run_link`, `run_link_ber`, `worker_pool` |
| `experiments.catalog` | `STUDIES`: every long study by name, as used by jobs and experiments |
| `jobs` | `JobManager`: one study at a time in the background, worker processes, cancel |
| `scene`, `analyzer` | what the live analyser measures, and the measurement |
| `labs` | `LABS`: one short computation per workspace, returning `Lines`, `Points`, `Eye` and readings |
| `api` | `create_app`; `/spectrum/sweep`, `/labs/<name>`, `/labs/<name>/table.csv`, `/jobs`, `/health`, `/shutdown` |
| `selfcheck` | `spectra-engine --self-check`: does this installation work? |

All `*Spec` and `*Config` classes are Pydantic models: they validate, explain errors in plain
words, and go straight to JSON for the API and the experiment records.

## Map of the interface (`desktop/frontend/src`)

- `components/controls.tsx`: every input. `NumberField` reads "1.5 MHz"; `look="bezel"` is for the
  borders of a screen.
- `visualizations/Plot.tsx`, `theme.ts`: the only place that touches Plotly. `savePlot` exports PNG.
- `stores/`: one Zustand store per workspace. `modules/<workspace>/`: its screen.
- Colour belongs to signals only (traces 1–4). Selected controls are inverted. Text stays ink.

## Next in Phase 7

1. API for settings, experiments and using the trained classifier.
2. Page registry, job store with progress and cancel, shared plot frame.
3. The other workspaces, in batches.
4. Tauri around the packaged engine. The engine package itself works: build it with the command
   at the top of `packaging/engine.spec`, test it with `SPECTRA_ENGINE_EXE` set. Rust and the Microsoft C++ Build Tools are
   not installed; that needs the owner's approval.
