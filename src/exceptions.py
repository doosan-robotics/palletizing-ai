"""Custom exception hierarchy for palletizing AI system."""


class PalletizingError(Exception):
    """Base exception for all palletizing errors."""


class PatternError(PalletizingError):
    """Raised when pattern generation fails."""


class SimulationError(PalletizingError):
    """Raised when MuJoCo simulation fails."""


class ReasoningError(PalletizingError):
    """Raised when Cosmos Reason2 inference fails."""


class ParseError(PalletizingError):
    """Raised when JSON parsing of AI output fails."""


class ConfigError(PalletizingError):
    """Raised when configuration is invalid."""
