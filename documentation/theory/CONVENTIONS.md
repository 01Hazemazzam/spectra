# SPECTRA mathematical conventions

This file is the contract. Code, tests, exports and the MATLAB scripts all follow it.
If code and this file disagree, one of them is a bug.

## 1. Signals

- A signal is `x[n] = x(n / fs)`, `n = 0 … N-1`, real (`float64`) or complex baseband (`complex128`), `x = I + jQ`.
- Length is set by **either** `duration` **or** `num_samples`. `N = round(duration · fs)`. If both are given and disagree, it is an error, never a silent choice.
- Phase is in radians in the engine, degrees in the UI. Frequency is in Hz everywhere.
- Average power is `P = mean(|x|²)`. A real sine of amplitude A has `P = A²/2`; a complex exponential has `P = A²`.
- Powers are relative to 1 unit² (shown as dB, not dBm: there is no physical impedance or calibration behind a synthetic signal).
- Square, triangle and sawtooth are sampled ideal waveforms, so they **do alias**. A band-limited (Fourier series) option is provided and is the default for measurements.
- Linear chirp: `φ(t) = 2π(f0·t + (f1−f0)·t²/(2T))`.

## 2. Noise and SNR

Three different ratios exist. They are never mixed or called just "SNR" in the engine.

| Name | Meaning |
|---|---|
| `snr_sample` | `P_signal / P_noise`, per sample, over the full sampled band |
| `EsN0` | energy per symbol / noise density |
| `EbN0` | energy per bit / noise density, `EsN0 = EbN0 · log2(M)` |

- Real noise: variance `σ² = P_noise`.
- Complex noise: total variance `σ² = N0`, so `N0/2` in I and `N0/2` in Q, independent (circular).
- With a unit-energy pulse and unit-energy symbols (`Es = 1`), `N0 = 1/EsN0` per complex sample, and `snr_sample = EsN0 / sps`.
- Oversampling therefore does **not** improve BER at fixed EbN0. A shifted BER curve usually means this rule was broken.
- For fading channels, EbN0 is the *average* received value, because `E[|h|²] = 1`.

## 3. Spectra

DFT: `X[k] = Σ x[n]·exp(−j2πkn/N)` (no scaling); the inverse has `1/N`. Same as NumPy and MATLAB.

With window `w` of length `L`, coherent sum `S1 = Σw`, and `S2 = Σw²`:

| Quantity | Two-sided formula | Unit | Use it for |
|---|---|---|---|
| Power spectrum | $\lvert X\rvert^2 / S_1^2$ | unit² | tone power, read at the peak |
| PSD | $\lvert X\rvert^2 / (f_s S_2)$ | unit²/Hz | noise and wideband signals, integrate for power |

- Real input → one-sided. All bins are doubled **except DC**, and except Nyquist when `nfft` is even.
- Complex input → always two-sided, `fftshift`ed to `[−fs/2, fs/2)`.
- Zero padding (`nfft > L`) interpolates the plot. It does not improve resolution.
- Bin spacing `Δf = fs/nfft`. Equivalent noise bandwidth `ENBW = fs·S2/S1²`. Resolution is reported as the ENBW, not the bin spacing.
- dB is `10·log10(power)`, reference 1 unit² (or 1 unit²/Hz). Floor for display only: −300 dB.
- Windows are **periodic** (DFT-even) for spectra and **symmetric** for FIR design.
- Welch: 50 % overlap by default, mean of the segment periodograms, no detrend unless asked.
- Spectrogram time stamps are segment centres.
- Peaks: local maxima above a threshold over the noise floor, refined by a parabola on the dB values of three bins. The parabola alone is biased (up to 0.3 dB for Hann), so its known bias for the window in use is tabulated and removed. Maxima that the side lobes of a stronger peak can explain are not reported.
- Noise floor: median of the PSD bins divided by the median-to-mean factor of a χ² variable with the right number of averages (`ln 2` for one periodogram).
- Occupied bandwidth: 99 % power by default, 0.5 % removed on each side. Also available: −3 dB width.

## 4. Filters

- IIR filters are designed and run as second-order sections. Transfer-function coefficients are exported for reading only.
- FIR high-pass and band-stop need an **odd** number of taps (type I). An even request is an error with an explanation.
- Group delay `τ(ω) = −dφ/dω` in samples. It is not defined where `|H| ≈ 0`; those points are returned as gaps.
- Causal filtering is the default. Zero-phase filtering squares the magnitude response and is labelled when used.

## 5. Digital modulation

- Bits enter a symbol MSB first. All maps are Gray coded: neighbouring points differ in one bit.
- Every constellation has **unit average energy**: `mean(|s|²) = 1`.

| Scheme | Definition |
|---|---|
| BPSK | `0 → +1`, `1 → −1` |
| QPSK, 16-QAM, 64-QAM | square, first half of the bits on I, second half on Q; per axis `level = (L−1) − 2k`, label `k XOR (k>>1)` |
| 8PSK | `exp(j2πk/8)`, label `k XOR (k>>1)` |
| M-ASK (M = 2, 4) | **unipolar**, levels `0 … M−1` scaled to unit average energy. 2-ASK is on-off keying |
| M-FSK (M = 2, 4) | tones at `(2k−M+1)·h·Rs/2`, rectangular pulse, unit energy per symbol |

- FSK uses no RRC. `h = 1` (default) gives orthogonal tones for non-coherent detection. Coherent detection restarts the phase at every symbol and may use `h = 0.5`.
- RRC pulse: unit energy `Σh² = 1`, roll-off `β`, length `span·sps + 1`. The singular points `t = 0` and `t = ±T/(4β)` use their limits. One filter delays by `span·sps/2` samples; TX + RX together by `span·sps`.

### Reference curves

Each curve the program draws carries one of these tags.

| Curve | Tag |
|---|---|
| BPSK, QPSK, 16/64-QAM, ASK, BER and SER on AWGN | exact (sum of Q-functions over all level transitions) |
| 8PSK BER and SER on AWGN | exact (numerical integral of the phase density) |
| Non-coherent and coherent orthogonal FSK | exact |
| BPSK/QPSK on flat Rayleigh, ideal channel knowledge | exact |
| `BER ≈ SER / log2(M)` | approximate, never used as a reference |

## 6. Channels

- Every random channel has `E[Σ|h_l|²] = 1`: the average received power equals the transmitted power.
- Rician: `h = √(K/(K+1))·e^{jθ} + √(1/(K+1))·CN(0,1)`, K linear.
- Block fading holds `h` for a block. Doppler fading uses a sum of sinusoids with autocorrelation `J0(2πf_D τ)`.
- Multipath: path delays in seconds, powers in dB, normalised to total power 1. Fractional delays use a windowed-sinc.
- CFO: multiply by `exp(j2πΔf·n/fs)`. Phase noise: Wiener process, increment variance `2π·B/fs`, `B` = two-sided 3 dB linewidth of the Lorentzian.
- Timing offset: delay `τ` in samples (fractional allowed) plus an optional clock error in ppm.
- Interference is set by SIR in dB relative to the measured signal power. Impulsive noise is Bernoulli-Gaussian (probability `p`, power ratio).
- Order when several are on: multipath/fading → timing → CFO and phase → interference → impulsive noise → AWGN.

## 7. Detection

- Energy detector on `N` complex samples: `T = Σ|x|²/(σ²/2) ~ χ²(2N)` under noise only. Real samples: `Σx²/σ² ~ χ²(N)`. The threshold is the exact χ² quantile.
- `Pd` is non-central χ² for a constant-energy signal and scaled χ² for a Gaussian signal.
- CA-CFAR threshold factor for independent cells each averaging `K` periodograms with `R` reference cells: `α = F⁻¹(1−Pfa; 2K, 2KR)`. For `K = 1` this is `R(Pfa^(−1/R) − 1)`.
- This formula **fails** if the cells are correlated: overlapped Welch segments or a window that spreads noise over neighbouring bins. The program marks the false-alarm rate as nominal in that case.

## 8. Adaptive filters

- `y[n] = wᴴ[n]·u[n]`, `e[n] = d[n] − y[n]`, `u[n] = [u[n], u[n−1], …]`.
- LMS: `w ← w + μ·u·e*`, stable in the mean for `0 < μ < 2/λ_max`. NLMS: `μ/(ε+‖u‖²)`, `0 < μ < 2`. RLS: forgetting factor `λ`, `P[0] = I/δ`.
- **Reference-input cancellation** needs a second sensor that hears the noise. **Single-channel** methods (adaptive line enhancer, adaptive notch) have only one input and rely on the interference being predictable. The interface keeps them as separate modes.

## 9. Metrics

- EVM (RMS) = `√(mean|r−s|² / mean|s|²)`, reference = average constellation power, in %. On AWGN with known symbols `EVM = 1/√EsN0`.
- Data-aided EVM uses the transmitted symbols; decision-directed EVM uses the decisions and reads too low at low SNR. The label always says which.
- SINR = `|s|² power / |r−s|² power` after gain correction.
- BER points carry a 95 % Clopper-Pearson interval. A point with zero errors is shown as an upper bound, not as zero.
- When errors come in groups (frames of a complete receiver), the interval uses the number of independent trials with the same variance between groups (Korn and Graubard, 1998).

## 10. Randomness

- One master seed → `numpy.random.SeedSequence`. Each Monte Carlo chunk takes its own spawned child, so results do not depend on the number of workers or on their order.
- Generator: PCG64. The seed, parameters, engine version and library versions are stored with every result.
