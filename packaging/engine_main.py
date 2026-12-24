"""Start of the packaged engine. Worker processes start here too, so freeze_support comes first."""

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from spectra.api.__main__ import main

    sys.exit(main())
