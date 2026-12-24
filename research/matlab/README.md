# Comparison with MATLAB

SPECTRA never needs MATLAB. These scripts let anybody with MATLAB repeat selected calculations and compare the numbers.

> **Status:** the scripts were written from the formulas and checked for correct syntax. They have **not been run in MATLAB yet**. Until somebody does, they are no evidence that SPECTRA and MATLAB agree.

## Run

In MATLAB R2019a or newer, without any toolbox:

```matlab
cd research/matlab
run_all
```

Every line says *passed* or *FAILED* with the largest relative difference. `run_all` returns the number of failures.

## What is compared

| Script | Content | Allowed difference |
|---|---|---|
| `check_spectrum` | Welch power spectrum and power spectral density | 1e-10 |
| `check_filters` | Butterworth and windowed-sinc low-pass: coefficients, response, output | 1e-9 |
| `check_modulation` | 16-QAM map, decisions, error count, root raised cosine, exact error rates | 1e-12, counts exact |
| `check_detection` | Energy detector threshold and detection probability, CFAR threshold and detections | 1e-9, detections exact |
| `check_adaptive` | LMS, NLMS and RLS, error signal and weights | 1e-8 |
| `check_equalizer` | MMSE and zero-forcing coefficients, predicted SINR | 1e-7 |

The scripts use the definitions in the mathematical conventions. They are written independently of the Python code.

## Data

`research/reference_data` holds one folder per script: `config.json` with all parameters, and CSV files with 17 significant digits. `uv run python scripts/reference_data.py` writes them again. A test makes sure that they still match the engine.

## Your own experiments

- `plot_experiment('file.json')` draws the error rates of an experiment exported as JSON.
- CSV files exported from a plot start with two comment lines: `readmatrix(file, 'CommentStyle', '#')`.
