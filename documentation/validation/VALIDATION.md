# Validation

How the numbers were checked, and what was not checked.

Every statement in the first table is an automatic test in `backend/tests/validation` or `backend/tests/unit`. Statistical tests use a fixed seed and an interval from the distribution of the result, not a tolerance chosen by hand.

## Checked against theory

| Topic | Compared with |
|---|---|
| Noise | Variance and split between I and Q ($\chi^2$ intervals), whiteness, normal distribution, reached signal-to-noise ratio |
| Spectrum | Level of white noise for every window, power of a tone, energy before and after the transform, variance against the predicted number of averages, frequency error against the Cramér-Rao bound |
| Filters | Closed formulas for Butterworth and Chebyshev magnitudes, equal ripple of elliptic filters, linear phase, side lobes of the window table, notch depth and width |
| Error rates in noise | Exact formulas for BPSK, QPSK, 8-PSK, 16-QAM, 64-QAM, ASK and FSK; unchanged for another number of samples per symbol |
| Error rates with fading | Closed formula for Rayleigh, numerical average for Rician |
| Channel | Moments of Rayleigh and Rician gains, Bessel autocorrelation, Lorentzian line of phase noise |
| Energy detector and CFAR | False alarms and detections against $\chi^2$ and F distributions |
| Adaptive filters | Wiener solution, settled error and learning time of LMS |
| Equaliser | Theoretical limits of zero forcing and MMSE; predicted against measured quality |
| Receiver | All bits correct with every impairment at once at low noise; close to theory at moderate noise |
| Confidence intervals | How often they hold the true rate, for independent errors and for errors that come in groups |
| Intervals with fading | Their width against the real spread of 3000 runs, because the bits of one symbol share a fade |
| Repeatability | The same seed gives the same result, for any number of worker processes |

## Points that looked wrong

Among the 121 error-rate points of the stored examples, three lie more than 3 standard deviations from theory, and one false-alarm rate does too. Chance alone gives fewer. Each was repeated once by hand with new random numbers. These runs are not automatic tests.

| Point | Repeated with | Distance from theory |
|---|---|---|
| Rician fading, QPSK, 17 dB (4.3 deviations) | 160 million bits | +0.24 %, 0.7 deviations |
| Coherent 2-FSK, 3 dB (3.4 deviations) | 24 million bits | +0.02 %, 0.3 deviations |
| BPSK, 9 dB (3.1 deviations) | 30 million bits | −1.9 %, 0.6 deviations |
| Greatest-of CFAR (3.2 deviations) | 20 million trials | at most 2.1 deviations over 25 thresholds |

The stored examples keep their original numbers.

## Not checked

- **No measured signals.** Everything was compared with theory and simulation, not with a recording from real hardware.
- **MATLAB scripts** were written for a comparison with MATLAB, but have not been run in MATLAB.
- **Zero errors.** The upper limit of a receiver point without any error assumes independent errors. It can be too low when errors come in rare, large groups.
- **Classifier.** The accuracy holds for signals like the training signals. Echoes and interference were not part of it.
- **Cells of a real spectrum** are slightly correlated. The false-alarm rate of CFAR is exact only for independent cells, and is marked as nominal otherwise.

## Check this installation

Settings has a self-check with three calculations and known answers. From the source code, `uv run pytest` runs all tests.
