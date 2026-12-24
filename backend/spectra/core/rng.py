"""Random-number policy: one master seed, independent spawned children (CONVENTIONS section 10)."""

import numpy as np

from .errors import ParameterError


def make_rng(
    seed: int | np.random.SeedSequence | np.random.Generator | None,
) -> np.random.Generator:
    if isinstance(seed, np.random.Generator):
        return seed
    if isinstance(seed, int) and seed < 0:
        raise ParameterError("The random seed must be zero or positive.")
    return np.random.Generator(np.random.PCG64(seed))


def spawn_seeds(seed: int, n: int) -> list[np.random.SeedSequence]:
    """Child seeds depend only on (seed, index), never on worker count or order."""
    return np.random.SeedSequence(seed).spawn(n)
