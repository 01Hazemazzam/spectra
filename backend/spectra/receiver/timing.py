import numpy as np
from numpy.typing import NDArray


def oerder_meyr(x: NDArray[np.complex128], sps: int) -> float:
    """Blind feed-forward timing: the sample offset (0 … sps) of the symbol instants.

    |x|² of a pulse-shaped signal has a spectral line at the symbol rate, and the phase of the line
    is the timing phase. Needs sps >= 3 and some excess bandwidth.
    """
    n = np.arange(x.size)
    line = np.sum((x.real**2 + x.imag**2) * np.exp(-2j * np.pi * n / sps))
    return float((-np.angle(line) / (2 * np.pi) * sps) % sps)


def _lagrange(y: list[complex], position: float) -> complex:
    """Four-point cubic interpolation; zero outside the signal."""
    i = int(position)
    if i < 1 or i + 2 >= len(y):
        return 0j
    m = position - i
    a, b, c, d = y[i - 1], y[i], y[i + 1], y[i + 2]
    return (
        -m * (m - 1) * (m - 2) / 6 * a
        + (m + 1) * (m - 1) * (m - 2) / 2 * b
        - (m + 1) * m * (m - 2) / 2 * c
        + (m + 1) * m * (m - 1) / 6 * d
    )


def _gardner_gain(taps: NDArray[np.float64], sps: int) -> float:
    """Slope of the detector's S-curve at zero, per sample, for unit-energy random symbols."""
    g = np.convolve(taps, taps)
    centre = g.size // 2

    def s_curve(offset: int) -> float:
        m = np.arange(-(centre // sps) + 2, centre // sps - 1) * sps + centre + offset
        return float(np.sum((g[m] - g[m - sps]) * g[m - sps // 2]))

    # The curve is a sine with the symbol period, so one point fixes it.
    return s_curve(1) / np.sin(2 * np.pi / sps) * 2 * np.pi / sps


def gardner(
    y: NDArray[np.complex128],
    start: float,
    count: int,
    sps: int,
    taps: NDArray[np.float64],
    bandwidth: float = 0.005,
    power: float = 1.0,
) -> NDArray[np.float64]:
    """Closed-loop timing recovery on the matched-filter output. Returns `count` symbol instants.

    Second-order loop with damping 0.707. `bandwidth` is the noise bandwidth times the symbol
    period. The second-order part follows a constant clock error without a lasting offset.

    The loop runs twice over the burst. The first pass only finds where the loop settles; a line
    through its second half gives the start value of the second pass. Otherwise the timing would
    still be moving during the preamble, and the channel estimate would be wrong for the payload.
    """
    scale = _gardner_gain(taps, sps) * power
    samples = y.tolist()
    first = _gardner_pass(samples, float(start), 0.0, count, sps, bandwidth, scale)
    half = np.arange(count // 2, count)
    rate, origin = np.polyfit(half, first[half] - half * sps, 1)
    if abs(origin - start) > sps / 2:  # the loop slipped a symbol; keep the preamble's timing
        rate, origin = 0.0, float(start)
    return _gardner_pass(samples, origin, rate, count, sps, bandwidth, scale)


def _gardner_pass(
    samples: list[complex], t: float, drift: float, count: int, sps: int, bandwidth: float,
    scale: float,
) -> NDArray[np.float64]:  # fmt: skip
    zeta = np.sqrt(0.5)
    theta = bandwidth / (zeta + 1 / (4 * zeta))
    kp = 2 * zeta * theta / scale
    ki = theta**2 / scale
    instants = np.empty(count)
    previous = _lagrange(samples, t - sps)
    for k in range(count):
        instants[k] = t
        now = _lagrange(samples, t)
        middle = _lagrange(samples, t - sps / 2)
        error = ((now - previous) * middle.conjugate()).real
        drift -= ki * error
        t += sps + drift - kp * error
        previous = now
    return instants
