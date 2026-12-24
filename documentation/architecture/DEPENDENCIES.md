# Dependency assessment

Checked on this machine on 2026-12-24.

| Item | Needed for | State |
|---|---|---|
| Windows 11 Pro, i7-11800H (8 cores), 16 GB RAM | all | OK |
| Python 3.12.14 (uv managed) | engine | OK, project has its own `.venv` and `uv.lock` |
| Python 3.14 (system default) | – | not used, left alone |
| Node 24, npm 11, pnpm | UI | OK |
| WebView2 159 | desktop window | OK |
| Rust (`rustup`, MSVC toolchain) | Tauri | OK, in `D:\dev`, not installed in the system |
| Linker and Windows SDK files | Tauri | OK, LLVM and `xwin` in `D:\dev`. The Visual Studio Build Tools are not needed |
| NSIS | installer | downloaded by the Tauri tool at first build |
| MATLAB | optional cross-check only | not used, see below |

Free space: 56 GB on C:, 293 GB on D:.

## Choices

- **matplotlib + reportlab** for PDF reports: offline, permissive licences, no browser needed.
- **marked + KaTeX** turn the documentation into HTML when the interface is built. They are not part of the program.
- **psutil** to watch the parent process.
- **hypothesis** for property tests, **ruff** for linting. Development only.
- All run-time packages are open source and work offline.

## MATLAB

SPECTRA never needs MATLAB. The scripts in `research/matlab/` need base MATLAB R2019a or newer and no toolbox. They have **not been executed** as part of this project, and their README says so. Their syntax was checked with MISS_HIT, and their formulas were repeated in Python against the same reference data.

## Risks

| Risk | Answer |
|---|---|
| Tauri + packaged Python is the hardest integration | prove a minimal start/stop build before the full UI |
| Large SciPy/scikit-learn bundle (about 200–300 MB expected) | exclude unused modules, measure after the first build |
| Unsigned executable triggers Windows SmartScreen | documented; a code-signing certificate costs money and is a separate decision |
