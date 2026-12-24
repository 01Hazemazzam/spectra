# Theory

The formulas behind the plots. Exact definitions, units and signs are in the conventions; how each step is computed is in the algorithms.

## Signals and noise

A signal is a list of samples $x[n] = x(n/f_s)$. Radio signals are written as complex samples $x = I + jQ$, which describe a band around the carrier with both sides kept apart. The average power is

$$P = \frac{1}{N}\sum_{n=0}^{N-1} |x[n]|^2$$

White noise has the same power density $N_0$ at every frequency. Sampled at $f_s$ it has the power $\sigma^2 = N_0 f_s$. How strong noise is can be stated in three ways:

$$\frac{E_s}{N_0} = \frac{E_b}{N_0}\log_2 M, \qquad \mathrm{SNR}_\text{sample} = \frac{E_s}{N_0}\cdot\frac{1}{\text{samples per symbol}}$$

$E_b/N_0$ compares energy per bit with noise density. It is the fair measure when different modulations are compared.

## Spectrum

The discrete Fourier transform splits $N$ samples into $N$ frequencies with spacing $f_s/N$:

$$X[k] = \sum_{n=0}^{N-1} x[n]\,w[n]\,e^{-j2\pi kn/N}$$

The window $w$ reduces leakage: without it, a strong tone would spread over the whole spectrum. The price is a wider line. The width is given as the equivalent noise bandwidth

$$\mathrm{ENBW} = f_s\,\frac{\sum w^2[n]}{\left(\sum w[n]\right)^2}$$

**Tones and noise need different scales.** A tone is read as *power* and does not depend on the resolution. Noise is read as *power density*, power per hertz. In a plot of power, the noise floor falls when the resolution gets finer; the tone stays.

A single spectrum of noise fluctuates as much as its own mean. Welch's method averages the spectra of $K$ segments, and the fluctuation falls with $1/\sqrt K$.

## Filters

A digital filter is described by its transfer function

$$H(z) = \frac{\sum_k b_k z^{-k}}{1 + \sum_k a_k z^{-k}}$$

- **FIR** filters have no denominator. They are always stable, and symmetric coefficients give the same delay at every frequency. Steep edges need many coefficients.
- **IIR** filters use feedback and need far fewer coefficients. Their delay changes with frequency, and they are stable only when all poles lie inside the unit circle.

| Type | Pass band | Stop band | Edge |
|---|---|---|---|
| Butterworth | flat | falls steadily | wide |
| Chebyshev I | ripple | falls steadily | steeper |
| Chebyshev II | flat | ripple | steeper |
| Elliptic | ripple | ripple | steepest for a given order |

The group delay $\tau(\omega) = -\mathrm{d}\varphi/\mathrm{d}\omega$ is the delay of a narrow group of frequencies. If it changes inside the band, pulses are distorted.

## Digital modulation

$\log_2 M$ bits select one of $M$ symbols. Neighbouring symbols differ in one bit (Gray code), because noise mostly leads to a neighbour.

Each symbol is sent as a root raised cosine pulse. The same filter in the receiver collects all of its energy, and the two filters together have zeros at all other symbol instants, so the symbols do not disturb each other. The signal occupies about $(1+\beta)R_s$, with roll-off $\beta$ and symbol rate $R_s$.

With $Q(x)$, the probability that a normal variable exceeds $x$, the bit error rate in white noise is

$$P_b = Q\!\left(\sqrt{\frac{2E_b}{N_0}}\right)\quad\text{for BPSK and QPSK}$$

$$P_b = \frac{1}{2}\,e^{-E_b/2N_0}\quad\text{for 2-FSK without phase knowledge}$$

Error rates of 16-QAM, 64-QAM and ASK are exact sums of $Q$ functions; the one of 8-PSK is an integral that is solved numerically.

**Error vector magnitude** is the average distance of the received symbols from the ideal ones. In white noise, $\mathrm{EVM} = 1/\sqrt{E_s/N_0}$.

## Channels

An echo with delay $\tau$ adds a turned and weaker copy of the signal. The channel then has the frequency response

$$H(f) = \sum_l h_l\,e^{-j2\pi f\tau_l}$$

Where the paths cancel, the band has holes. Echoes matter when the delay is not small compared with the symbol period.

When many paths add up at random, the gain itself is random. **Rayleigh fading** has no direct path, **Rician fading** has one that is $K$ times stronger than the rest. For BPSK with an average $\bar\gamma = E_b/N_0$ on a Rayleigh channel:

$$P_b = \frac{1}{2}\left(1 - \sqrt{\frac{\bar\gamma}{1+\bar\gamma}}\right) \approx \frac{1}{4\bar\gamma}$$

It falls only tenfold per 10 dB, because now and then the signal nearly vanishes.

A receiver that divides by the gain also divides the noise by it. The mean of $1/|h|^2$ is infinite for Rayleigh and Rician fading, so the error vector magnitude has no average there. The study leaves it out.

A moving receiver changes the gain over time, with a maximum Doppler shift $f_D$ and the autocorrelation $J_0(2\pi f_D\tau)$.

## Detection

A detector compares a number with a threshold. Two kinds of mistakes exist: a **false alarm** in noise alone, and a **missed** signal. Lowering the threshold trades one for the other. The ROC curve shows the detection probability for every false-alarm probability.

The **energy detector** adds up the energy of $N$ samples. In noise alone the sum follows a $\chi^2$ distribution, which gives the threshold for any wanted false-alarm rate:

$$T = \sigma^2\,\tfrac{1}{2}\,F^{-1}_{\chi^2}\!\left(1-P_{fa};\,2N\right)$$

It must know the noise power. A **CFAR** detector does not: it estimates the noise from the neighbouring cells. For the mean of $R$ cells the threshold is $\alpha$ times that mean, with

$$\alpha = R\left(P_{fa}^{-1/R}-1\right)$$

It is higher than with known noise, because the estimate is uncertain itself.

## Adaptive filters

An adaptive filter adjusts its weights $\mathbf w$ so that its output follows a wanted signal $d$. The best fixed weights are the Wiener solution

$$\mathbf w_o = \mathbf R^{-1}\mathbf p,\qquad \mathbf R = E\{\mathbf u\mathbf u^H\},\quad \mathbf p = E\{\mathbf u\,d^*\}$$

| Algorithm | Step | Learning speed |
|---|---|---|
| LMS | $\mathbf w \leftarrow \mathbf w + \mu\,\mathbf u\,e^*$ | depends on input power and colour |
| NLMS | $\mu$ divided by $\lVert\mathbf u\rVert^2$ | does not depend on the power |
| RLS | uses an estimate of $\mathbf R^{-1}$ | nearly independent of colour, more work per sample |

A large step learns fast and settles with a larger error. That is why algorithms may only be compared at an equal settled error or an equal speed.

## Receiver

A receiver does not know when the signal starts, how far its oscillator is off, or what the channel did. It measures all of this from a known preamble. Every estimate has an error of its own, so a real receiver needs more energy than theory for ideal knowledge. This difference is the *loss against theory*.

An **equaliser** undoes the echoes. Zero forcing removes them completely, but amplifies the noise in the holes of the band. MMSE looks for the smallest total error of both. With low noise they become equal.

## How sure is a measured error rate?

An error rate measured from $k$ errors in $n$ bits is an estimate. The 95 % interval shown is the Clopper-Pearson interval, which is based on the exact binomial distribution. As a rule of thumb, 100 errors give about ±20 %.

This assumes that errors are independent. In a complete receiver they are not: one wrong phase spoils half a frame. There, SPECTRA compares the frames with each other and uses the number of *independent* bits that would show the same variation (Korn and Graubard, 1998). The bars get longer, and they are honest.
