# Handoff: where the project stands

Read this first, then `theory/CONVENTIONS.md`. The checklist is `architecture/ROADMAP.md`.

- Branches: `main` holds the finished version 0.1.0, `build/engine` is the working branch. Public repository: `01Hazemazzam/spectra`.
- Known flaws in the Spectrum Analyzer: a new *Center* is ignored at full span, and typed right after *Span* it still uses the old span.
- All 13 workspaces, the experiment store, reports, documentation, MATLAB files and the Windows program exist.
- See it in a browser: `cd desktop/frontend && npm run dev`, then http://127.0.0.1:5173. This starts the engine too. Its experiments go to `build/dev-data`, not to the real data folder.

## Commands

| What | Command |
|---|---|
| Engine tests | `uv run pytest` (add `-m "not slow"` for the fast ones) |
| Lint and format | `uv run ruff check backend scripts`, `uv run ruff format backend scripts` |
| Interface tests | `cd desktop/frontend && npx tsc --noEmit -p . && npm test` |
| Package the engine | command at the top of `packaging/engine.spec` |
| Windows program and installer | in Git Bash: `source packaging/toolchain.sh`, then `cd desktop && npm run installer` (`npm run app` for the program only) |
| Test the packaged engine | `SPECTRA_ENGINE_EXE=build/engine/spectra-engine/spectra-engine.exe uv run pytest backend/tests/integration/test_api.py backend/tests/integration/test_jobs.py` |
| Test the real window | `node desktop/tests/window.mjs [SPECTRA.exe] [folder for pictures]` |
| Reference data for MATLAB | `uv run python scripts/reference_data.py` |
| Example experiments | `uv run python scripts/run_examples.py` |
| Speed | `uv run python scripts/benchmark.py` |

## Memory: read this before starting processes

`spectra/__init__.py` limits OpenBLAS to one thread **before NumPy loads**. Without that every
process reserves more than 1 GB, and 12 workers brought down other programs on the development
computer (2026-12-24). Import `spectra` before `numpy` in every entry point and script. A test
(`test_processes_stay_small`) guards it. Tests use two workers (`--workers 2`).

## Rust without Visual Studio

Rust, LLVM and the Windows SDK files are in `D:\dev`, not in the system. `packaging/toolchain.sh`
sets the paths for one terminal. Do not run `rustup update` there.

## Map of the engine (`backend/spectra`)

| Package | Entry points |
|---|---|
| `signals` | `SignalSpec`, `generate` |
| `spectrum` | `welch`, `periodogram`, `spectrogram`, `zoom_band`, `find_peaks`, `noise_floor` |
| `filters` | `FilterSpec`, `design`, `analyze`, `apply_filter` |
| `modulation` | `get_constellation`, `shape_pulses`, `matched_filter`, `fsk_modulate`, `eye_traces` |
| `channels` | `ChannelSpec`, `apply_channel` |
| `metrics` | `ber_awgn`, `ber_fading`, `evm`, `sinr`, `ErrorCount` (also intervals for errors that come in groups) |
| `detection` | `energy_detect`, `cfar`, `adaptive_noise_floor`, `occupancy` |
| `adaptive` | `adapt`, `cancel_noise`, `enhance_lines`, `adaptive_notch`, `wiener_fir`, mitigation |
| `classification` | `ClassifierSpec`, `train_classifier` |
| `receiver` | `transmit`, `receive`, `ReceiverConfig` |
| `experiments` | `run_ber`, `run_roc`, `run_link`, `run_link_ber`, `run_convergence`, `worker_pool` |
| `experiments.catalog` | `STUDIES`: every long study by name |
| `experiments.plan`, `.store`, `.summary`, `.examples` | what is run, how it is stored, the few numbers that compare cases, the nine examples |
| `reporting` | `report(record)`: the PDF. `tables`: the CSV |
| `jobs` | `JobManager`: one plan at a time in the background, worker processes, cancel |
| `scene`, `analyzer` | what the live analyser measures, and the measurement |
| `labs` | `LABS`: one short computation per laboratory, returning `Lines`, `Points`, `Eye` and readings |
| `api` | `create_app`; `/spectrum/sweep`, `/labs`, `/jobs`, `/experiments`, `/settings`, `/health`, `/shutdown` |
| `selfcheck` | `spectra-engine --self-check`: does this installation work? |

All `*Spec` and `*Config` classes are Pydantic models: they validate, explain errors in plain
words, and go straight to JSON for the API and the experiment records.

## Map of the interface (`desktop/frontend/src`)

- `components/controls.tsx`: every input. `NumberField` reads "1.5 MHz"; `look="bezel"` is for the
  borders of a screen. `CaseTable`, `SaveBox` and `LabPage` are shared by the screens.
- `visualizations/Plot.tsx`, `theme.ts`: the only place that touches Plotly. `Panel` is the frame of
  every plot (title, legend, export). `StudyPlots` draws every kind of study.
- `stores/`: one Zustand store per workspace. `modules/<workspace>/`: its screen.
- `modules/documentation`: reads the Markdown files of `documentation/` at build time (`markdown.ts`).
- Colour belongs to signals only (traces 1–4). Selected controls are inverted. Text stays ink.
  Labels are 14 px: below that the dot of the letter i touches its stem at 100 % scaling.
