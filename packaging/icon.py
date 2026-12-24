"""Draw the program icon: the spectrum of an AM signal, computed by the engine.

Run: python packaging/icon.py, then in desktop/: npx tauri icon src-tauri/icons/icon.svg
"""

from pathlib import Path

import numpy as np

import spectra  # noqa: F401  (limits BLAS threads before NumPy loads)
from spectra.core import db
from spectra.spectrum import welch

fs, n = 1.0, 4096
t = np.arange(n)
x = (1 + 0.35 * np.cos(2 * np.pi * 0.11 * t)) * np.cos(2 * np.pi * 0.25 * t)
rng = np.random.default_rng(1)
s = welch(x + 0.02 * rng.standard_normal(n), fs, 64, 0.5, window="hann", nfft=512)
part = (s.freqs > 0.06) & (s.freqs < 0.44)
f, level = s.freqs[part], db(s.psd[part])
px = 56 + 400 * (f - f[0]) / (f[-1] - f[0])
py = 400 - 290 * np.clip((level - level.max() + 42) / 42, 0, 1)
line = " ".join(f"{a:.1f},{b:.1f}" for a, b in zip(px, py, strict=True))
svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
<rect x="16" y="16" width="480" height="480" rx="72" fill="#1c1e20"/>
<path d="M56 400H456" stroke="#5a6065" stroke-width="10"/>
<polyline points="{line}" fill="none" stroke="#f0a30a" stroke-width="26" stroke-linejoin="round"
 stroke-linecap="round"/>
</svg>
"""
Path(__file__).parents[1].joinpath("desktop/src-tauri/icons/icon.svg").write_text(svg, "utf-8")
