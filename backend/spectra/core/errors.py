class SpectraError(Exception):
    """Base class for errors the user can act on. The message is shown in the interface."""


class ParameterError(SpectraError, ValueError):
    """A parameter is out of range or two parameters contradict each other."""


class LimitError(SpectraError):
    """The request is valid but larger than the configured sample limit."""
