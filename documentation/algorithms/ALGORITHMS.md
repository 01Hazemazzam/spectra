# Algorithms

What the program does, step by step, and which choices were made. The names in brackets are the packages in `backend/spectra`.

## Spectrum estimation (`spectrum`)

- **Welch**: segments with 50 % overlap by default, periodic window, mean of the periodograms. One-sided for real signals, two-sided for I/Q.
- **Effective averages**: overlapping segments are not independent. Their number is reduced by the correlation of the windows, and this reduced number is used wherever a threshold needs it.
- **Noise floor**: median of the bins, divided by the ratio of median to mean of the matching gamma distribution. A few strong signals do not move it.
- **Peaks**: local maxima above a threshold, refined by a parabola through three bins in dB. The remaining error of the parabola is known for each window; it is tabulated and removed. A maximum that a side lobe of a stronger line can explain is not reported.

## Filters (`filters`)

- FIR filters are windowed ideal responses, scaled to gain 1 in the middle of a pass band.
- IIR filters are designed with SciPy as zeros and poles and always computed as second-order sections. The program checks that the rounded sections are stable and keep the designed gain within 1 % at the band edges. If not, the design is refused with a reason.
- The notch is a second-order filter with zeros on the unit circle and gain 1 at 0 Hz and at half the sampling frequency.

## Modulation and channel (`modulation`, `channels`)

- Fractional delays use a windowed sinc interpolator.
- Doppler fading is a sum of sinusoids. Phase noise is a random walk of the phase.
- Order of the effects: echoes and fading, timing, frequency and phase, interference, impulses, noise.

## Detection (`detection`)

- **CFAR**: *cell averaging* uses the mean of all reference cells, *greatest of* and *smallest of* the larger or smaller mean of the two sides, *ordered* the cell at 3/4 of the sorted list. The threshold factor of the last three is found by numerical integration of the false-alarm probability.
- When the spectrum was made with overlapping segments or a window that couples neighbouring bins, the cells are not independent. The false-alarm rate is then marked as nominal.
- **Adaptive noise floor**: start at the median, drop every cell above the level that noise exceeds once in a thousand, take the mean of the rest, and repeat until nothing changes. The mean is corrected for the part that was cut off.
- **Occupancy**: share of time that each bin of a spectrogram lies above the threshold, corrected for false alarms. Neighbouring bins are joined to bands.

## Adaptive filtering and interference removal (`adaptive`)

- **LMS, NLMS, RLS** as defined in the conventions. LMS refuses a step size that could diverge.
- **Two sensors**: the filter predicts the interference in the main input from the reference input. What cannot be predicted is the cleaned signal.
- **Line enhancer**: the filter predicts the input from its own past. Only narrowband parts are predictable over a long delay.
- **Adaptive notch**: a narrow notch whose frequency follows the phase step of its own state.
- **Excision**: bins that stand out of the local spectrum are set to zero, in overlapping blocks. The wanted signal loses the same bins.
- **Blanking**: samples far above the typical magnitude are set to zero. The typical magnitude comes from the median, so rare impulses do not change it.

## Receiver (`receiver`)

A frame consists of 8 equal blocks of 16 symbols, 128 training symbols, and the payload with one known pilot after every 16 data symbols (adjustable).

1. **Find the frame.** The signal is correlated with itself one block later. This works with unknown timing, phase and channel. The angle of the correlation gives the coarse frequency offset, up to 1/32 of the symbol rate.
2. **Correct the coarse offset**, before the matched filter. Otherwise a large offset would move the signal partly out of the filter.
3. **Matched filter.**
4. **Timing.** The training part gives the exact start. Then one of three methods is used: *preamble only* keeps this timing, *Oerder-Meyr* measures the phase of the symbol clock in $|x|^2$, and the *Gardner loop* follows the clock through the whole frame. The loop runs twice, so that it has settled before the training part is used.
5. **Fine frequency offset.** Maximum likelihood on the preamble, together with an unknown channel.
6. **Channel estimate.** Least squares on the preamble. What is left over gives the noise power.
7. **Equaliser.** 31 coefficients by default; zero forcing or MMSE. The MMSE result is scaled so that the wanted symbol has gain 1.
8. **Phase tracking.** *Pilots*: the phase at the pilots, smoothed over five pilots, with straight lines in between. *Decisions*: a second-order loop that compares each symbol with its decision. The loop needs no pilots, but a run of wrong decisions can make it settle a quarter turn away for QPSK and QAM.
9. **Decide the bits.**

The receiver function is never given the sent bits or the true errors of the channel. A test checks this. Errors are counted outside.

## Modulation classifier (`classification`)

A random forest decides from ten features: spread and higher moments of the envelope, the strength of spectral lines in the 1st, 2nd, 4th and 8th power of the signal, and the spread of the instantaneous frequency. None depends on gain or phase. The classifier knows the number of samples per symbol and the roll-off. It is trained in each study and tested on signals made with other random numbers.

## Monte Carlo studies (`experiments`)

- Work is cut into blocks. Each block has its own random numbers, derived from the seed, the point and the number of the block.
- Blocks are used in order, and the stop rule is checked after each one. The result is the same for any number of worker processes.
- A point of a receiver study uses at least 20 frames, because errors inside one frame go together.
