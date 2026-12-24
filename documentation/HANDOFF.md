# Handoff: where the project stands

Updated at the end of every phase. Read this first, then `theory/CONVENTIONS.md`.

- Branch: `build/engine`. `main` has only the planning documents.
- Run the tests: `uv run pytest`. Lint: `uv run ruff check backend`.
- Phases 1–6 (the whole DSP engine) are written and tested. No API, no user interface and no
  desktop program exist yet.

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

All `*Spec` and `*Config` classes are Pydantic models: they validate, explain errors in plain
words, and go straight to JSON for the API and the experiment records.

## Next: Phase 7

1. Install Rust and the Microsoft C++ Build Tools (needs the owner's approval).
2. Prove a minimal Tauri window that starts and stops the packaged engine.
3. API layer, then one Spectrum Analyzer mockup for approval, then the other workspaces.
