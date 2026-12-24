# Dependency assessment

Checked on this machine on 2026-12-24.

| Item | Needed for | State |
|---|---|---|
| Windows 11 Pro, i7-11800H (8 cores), 16 GB RAM | all | OK |
| Python 3.12.14 (uv managed) | engine | OK, project has its own `.venv` and `uv.lock` |
| Python 3.14 (system default) | – | not used, left alone |
| Node 24, npm 11, pnpm | UI | OK |
| WebView2 159 | desktop window | OK |
| Rust (`rustup`, MSVC toolchain) | Tauri | **missing** |
| Microsoft C++ Build Tools + Windows SDK | Tauri | **missing**, several GB, needs an administrator prompt |
| NSIS | installer | downloaded by the Tauri tool at first build |
| MATLAB | optional cross-check only | not used, see below |

Free space: 56 GB on C:, 293 GB on D:.

## Choices

- **matplotlib + reportlab** for PDF reports: offline, permissive licences, no browser needed.
- **psutil** to watch the parent process.
- **hypothesis** for property tests, **ruff** for linting. Development only.
- All run-time packages are open source and work offline.

## MATLAB

SPECTRA never needs MATLAB. The scripts in `research/matlab/` are written for base MATLAB plus the toolboxes named in each file. They have **not been executed** as part of this project. The document that ships with them says so.

## Risks

| Risk | Answer |
|---|---|
| Tauri + packaged Python is the hardest integration | prove a minimal start/stop build before the full UI |
| Large SciPy/scikit-learn bundle (about 200–300 MB expected) | exclude unused modules, measure after the first build |
| Unsigned executable triggers Windows SmartScreen | documented; a code-signing certificate costs money and is a separate decision |
