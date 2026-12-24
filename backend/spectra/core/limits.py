from .errors import LimitError, ParameterError

DEFAULT_MAX_SAMPLES = 5_000_000
_max_samples = DEFAULT_MAX_SAMPLES


def get_max_samples() -> int:
    return _max_samples


def set_max_samples(value: int) -> None:
    global _max_samples
    if value < 1024:
        raise ParameterError("The sample limit must be at least 1024.")
    _max_samples = int(value)


def check_samples(n: int, what: str = "This request") -> int:
    if n > _max_samples:
        raise LimitError(
            f"{what} needs {n:,} samples; the limit is {_max_samples:,}. "
            "Shorten it or raise the limit in Settings."
        )
    return int(n)
