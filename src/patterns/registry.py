"""Pattern registry for lookup by name."""

from src.patterns.base import PatternBase


class PatternRegistry:
    """Registry of available pattern generators.

    Usage as decorator:
        @PatternRegistry.register
        class MyPattern(PatternBase): ...

    Lookup:
        pattern = PatternRegistry.get("Column Stack")
        all_names = PatternRegistry.list_all()
    """

    _patterns: dict[str, PatternBase] = {}

    @classmethod
    def register(cls, pattern_cls: type[PatternBase]) -> type[PatternBase]:
        """Register a pattern class. Used as @PatternRegistry.register decorator."""
        instance = pattern_cls()
        cls._patterns[instance.name] = instance
        return pattern_cls

    @classmethod
    def get(cls, name: str) -> PatternBase:
        """Get pattern instance by name. Raises KeyError if not found."""
        if name not in cls._patterns:
            available = list(cls._patterns.keys())
            raise KeyError(f"Pattern '{name}' not found. Available: {available}")
        return cls._patterns[name]

    @classmethod
    def list_all(cls) -> list[str]:
        """List all registered pattern names (sorted)."""
        return sorted(cls._patterns.keys())

    @classmethod
    def get_all(cls) -> dict[str, PatternBase]:
        """Get all registered patterns."""
        return dict(cls._patterns)

    @classmethod
    def clear(cls) -> None:
        """Clear all registrations. For testing only."""
        cls._patterns = {}
