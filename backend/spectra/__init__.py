"""SPECTRA DSP engine. Mathematical conventions: documentation/theory/CONVENTIONS.md."""

import os

# Must be set before NumPy loads. OpenBLAS reserves about 32 MB per thread, once for NumPy and once
# for SciPy: 1 GB per process on a 16-thread computer, times the number of workers. That can use up
# the memory of the whole computer. The engine works in parallel through processes, so one thread
# per process is also the fastest choice. Worker processes inherit the setting.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")


__version__ = "0.1.0"
