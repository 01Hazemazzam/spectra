# Test strategy

| Level | Folder | Question it answers |
|---|---|---|
| Unit | `backend/tests/unit` | does each function follow CONVENTIONS.md, including edge cases and bad input? |
| Integration | `backend/tests/integration` | do modules, API and jobs work together? |
| Validation | `backend/tests/validation` | do the numbers agree with closed-form theory? |

## Rules

1. **Compare with theory, not with ourselves.** A SciPy wrapper is not tested against the same SciPy call. Use closed forms, Parseval, known limits, or a slow direct implementation.
2. **Statistical tests use a fixed seed and an interval from the distribution**, not a hand-picked tolerance. BER points need at least 100 errors; the theory value must lie inside the 99.9 % binomial interval.
3. **Deterministic tests** use a tolerance written next to the reason for it.
4. **Metamorphic checks** where no closed form exists: changing `sps` must not move a BER curve; scaling a signal by 2 adds 6.02 dB; changing the worker count must not change a result.
5. A failing validation is reported as failing. Tolerances are not widened to make a test pass unless the reason is written in the test.

## Mandatory validation

| Topic | Reference | Phase |
|---|---|---|
| AWGN variance, achieved SNR | χ² interval | 1 |
| FFT frequency accuracy | known tone, Parseval | 2 |
| PSD level | white noise σ²/fs, tone power | 2 |
| Filter response | analytic Butterworth/Chebyshev magnitude, linear phase delay | 3 |
| Modulation round trip | bits in = bits out | 4 |
| BPSK, QPSK (and all other) BER | exact curves | 4 |
| Channel statistics | Rayleigh/Rice moments, J0 autocorrelation | 4 |
| Energy detector ROC | χ² theory | 5 |
| CFAR false-alarm rate | F-distribution threshold | 5 |
| Adaptive convergence | Wiener solution, LMS misadjustment | 5 |
| Equaliser | matched-filter bound, MMSE ≥ ZF | 6 |
| Receiver bit recovery | zero errors at high SNR, near theory at moderate SNR | 6 |
| Reproducibility | same seed → same bytes, any worker count | 1, 8 |

Run: `uv run pytest`. Fast subset: `uv run pytest -m "not slow"`.
