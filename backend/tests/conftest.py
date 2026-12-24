import sys
from pathlib import Path

import spectra  # noqa: F401  (first: it limits the memory of the math library, before NumPy loads)

sys.path.insert(0, str(Path(__file__).parent))
