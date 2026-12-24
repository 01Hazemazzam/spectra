"""What each kind of experiment does, assumes and cannot say. Every sentence describes the code."""

from typing import Any

COUNTING = [
    "Random bits are mapped to symbols, passed through the channel and decided again. Bit and "
    "symbol errors are counted by comparing with the sent bits. The error rate at each Eb/N0 is the "
    "number of errors divided by the number of bits.",
]
WAVEFORM = (
    "The symbols are shaped with a root raised cosine filter, noise is added to the samples, and a "
    "matched filter with ideal timing feeds the decision."
)
SYMBOL = "There is one sample per symbol: the pulse shape is left out."
FSK = (
    "Every symbol is one of several tones. The receiver compares each symbol period with every tone "
    "and decides for the one that fits best."
)

METHOD: dict[str, list[str]] = {
    "ber": [
        "The simulation runs in blocks. Each block has its own random numbers, derived from the "
        "seed, the point and the block number. A point ends when it has collected the wanted number "
        "of bit errors or has reached the largest number of bits.",
    ],
    "link": [
        "Complete frames are sent: preamble, payload and pilots. The channel is applied to the "
        "samples. The receiver finds the frame, corrects frequency and timing, estimates the "
        "channel, equalises, tracks the phase and decides the bits. It knows the preamble, the pilot "
        "positions and the frame format, but not the channel and not the sent bits.",
        "Errors are counted outside the receiver, against the sent bits. A frame that the receiver "
        "misses counts as half of its bits wrong. Each frame uses new data, noise and fading.",
        "A point ends when it has collected the wanted number of bit errors and of frames, or has "
        "reached the largest number of frames.",
    ],
    "roc": [
        "Every trial is evaluated twice: once with noise only and once with noise and signal. The "
        "share of noise-only trials above the threshold is the false-alarm rate; the share of "
        "trials with signal above it is the detection rate.",
        "The thresholds are computed from the wanted false-alarm probabilities, not fitted to the "
        "simulated data. The measured false-alarm rate is therefore a test of the threshold formula. "
        "All thresholds use the same trials.",
    ],
    "convergence": [
        "The adaptive filters identify an unknown system: a random complex impulse response with "
        "unit energy. All filters get the same input, the same system and the same noise, so their "
        "curves can be compared directly.",
        "Two quantities are averaged over independent runs. The excess error is the squared error "
        "without the measurement noise. The weight error, also called misalignment, is the "
        "squared distance between the weights and the unknown system.",
        "The final weight error is the mean over the last tenth of the record. The speed is the "
        "first sample with a weight error of −20 dB or less, the same level for all filters.",
    ],
    "classifier": [
        "Signals with random data, carrier phase, timing and carrier offset are generated for every "
        "modulation and noise level. Ten features are computed from each signal: moments of the "
        "envelope, spectral lines of powers of the signal, and statistics of the instantaneous "
        "frequency.",
        "A random forest is trained on one set of signals and tested on a second set made with other "
        "random numbers. Only the test set counts for the accuracy.",
    ],
}

ASSUMPTIONS: dict[str, list[str]] = {
    "ber": [
        "Noise is white, Gaussian and circular, with power density N0. The mean symbol energy is 1.",
        "The dashed reference is the exact formula for the same modulation and channel.",
    ],
    "link": [
        "Noise is white, Gaussian and circular. Eb/N0 refers to the payload symbols; the energy of "
        "preamble and pilots is not charged to the bits.",
        "The first path starts at the receiver input; path powers are relative and are normalised to "
        "a total of 1.",
        "The dashed reference holds for ideal synchronisation in white noise alone. It is not the "
        "best possible result for a channel with echoes or fading.",
    ],
    "roc": [
        "Noise is white, Gaussian and circular.",
        "The dashed reference is the exact formula for the same detector.",
    ],
    "convergence": [
        "The unknown system has the same length as the filters and does not change during a run.",
        "Measurement noise is white, Gaussian and independent of the input.",
        "All weights start at zero.",
    ],
    "classifier": [
        "The number of samples per symbol and the pulse roll-off are known to the classifier.",
        "The channel adds white Gaussian noise only; there are no echoes and no interference.",
        "Every modulation and noise level is equally frequent.",
    ],
}

LIMITS: dict[str, list[str]] = {
    "ber": [
        "Ideal synchronisation: a real receiver needs more energy. The study “BER, full "
        "receiver” shows how much.",
    ],
    "link": [
        "Bit errors come in groups inside a frame, above all when a frame is missed. The intervals "
        "allow for this through the differences between frames. A point without any error gives no "
        "such information, so its upper limit assumes independent errors.",
        "The results hold for this frame format and these loop settings.",
    ],
    "roc": [
        "Points of one curve share their trials, so neighbouring points deviate in the same "
        "direction.",
    ],
    "convergence": [
        "The curves are averages. A single run fluctuates around them.",
        "The step sizes decide the comparison: a fair ranking needs equal settled errors.",
    ],
    "classifier": [
        "The accuracy holds for signals like the training signals. Echoes, interference, other "
        "pulse shapes or other modulations were not tested.",
        "The confusion table covers all noise levels together.",
    ],
}


def method(kind: str, specs: list[dict[str, Any]]) -> list[str]:
    if kind != "ber":
        return METHOD[kind]
    fsk = [s["scheme"].endswith("fsk") for s in specs]
    linear = {s["mode"] for s, f in zip(specs, fsk, strict=True) if not f}
    used = [
        *([WAVEFORM] if "waveform" in linear else []),
        *([SYMBOL] if "symbol" in linear else []),
        *([FSK] if any(fsk) else []),
    ]
    return COUNTING + used + METHOD[kind]


def assumptions(kind: str, specs: list[dict[str, Any]]) -> list[str]:
    """Only what holds for the settings of these cases."""
    first, *rest = ASSUMPTIONS[kind]
    if kind == "ber":
        blind = [s["scheme"].endswith("fsk") and not s["fsk_coherent"] for s in specs]
        known = "The receiver knows carrier phase, frequency and timing exactly."
        if all(blind):
            known = "The receiver knows frequency and timing exactly, but not the carrier phase."
        elif any(blind):
            known += " The non-coherent receiver does not use the phase."
        coded = "Symbols are equally likely"
        gray = any(not s["scheme"].endswith("fsk") for s in specs)
        first = [first, known, coded + (" and Gray coded." if gray else ".")]
        if any(s["fading"] != "none" for s in specs):
            first.append(
                "The fading gain is independent from symbol to symbol and known to the receiver."
            )
        return first + rest
    if kind == "roc":
        found = {s["detector"] == "energy" for s in specs}
        return [
            first,
            *(["The energy detector knows the noise power."] if True in found else []),
            *([
                "CFAR reference cells contain noise only, with the same mean power as the cell "
                "under test.",
                "The CFAR target fluctuates from trial to trial (Swerling 1).",
            ] if False in found else []),
            *rest,
        ]  # fmt: skip
    return ASSUMPTIONS[kind]


def without_effect(kind: str, spec: dict[str, Any]) -> set[str]:
    """Stored settings that this case does not use."""
    if kind == "link":  # the study sets these itself for every point and frame
        return {"link.ebn0_db", "link.channel.snr_db", "link.channel.seed"}
    if kind == "roc":
        return {"train"} if spec["detector"] == "energy" else {"signal", "samples"}
    if kind != "ber":
        return set()
    fsk = spec["scheme"].endswith("fsk")
    out = {"mode", "rolloff", "span"} if fsk else {"fsk_h", "fsk_coherent"}
    if spec["mode"] == "symbol":
        out |= {"sps", "rolloff", "span"}
    if spec["fading"] != "rician":
        out.add("k_factor_db")
    return out


LAB_METHOD = [
    "This record holds the settings and readings of one laboratory. The figures are computed again "
    "from the stored settings and seed when the report is made.",
]
LAB_LIMITS = ["One record with one seed: another seed gives slightly different readings."]


def data_limits(kind: str, cases: list[dict[str, Any]]) -> list[str]:
    """Weak spots of these particular numbers."""
    out = []
    if kind in ("ber", "link"):
        wanted = {c["label"]: c["spec"]["min_errors"] for c in cases}
        few = [
            f"{c['label']} at {p['ebn0_db']:g} dB ({p['ber']['errors']})"
            for c in cases
            for p in c["result"]["points"]
            if p["ber"]["errors"] < wanted[c["label"]]
        ]
        if few:
            shown = ", ".join(few[:8]) + (f" and {len(few) - 8} more" if len(few) > 8 else "")
            out.append(
                "These points ended at the size limit with fewer bit errors than wanted, so their "
                f"intervals are wide: {shown}."
            )
    if kind == "ber" and any(
        c["spec"]["fading"] != "none" and all(p["evm"] is None for p in c["result"]["points"])
        for c in cases
    ):
        out.append(
            "The error vector magnitude is left out for fading. The receiver divides by the gain, "
            "and near a deep fade the error has no upper limit, so its average never settles."
        )
    if kind == "roc":
        for c in cases:
            low = min(p["pfa"]["errors"] for p in c["result"]["points"])
            if low < 100:
                out.append(
                    f"{c['label']}: the lowest false-alarm point rests on {low} events only. More "
                    "trials would make it more certain."
                )
    if kind == "classifier":
        n = min(c["result"]["test_signals"] for c in cases)
        out.append(f"With {n} test signals per case, differences of about "
                   f"{100 * 1.96 * (0.5 / n) ** 0.5:.1f} percentage points can be chance.")  # fmt: skip
    return out
