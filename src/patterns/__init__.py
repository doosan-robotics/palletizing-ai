"""Palletizing pattern generators."""

from src.patterns.base import PatternBase
from src.patterns import placement_calc  # noqa: F401
from src.patterns.registry import PatternRegistry

# Import pattern modules to trigger @PatternRegistry.register decorators
from src.patterns.brick import BrickPattern
from src.patterns.column import ColumnStackPattern
from src.patterns.interlock import FullInterlockPattern, PartialInterlockPattern
from src.patterns.pinwheel import PinwheelPattern
from src.patterns.hybrid_pinwheel import HybridPinwheelPattern
from src.patterns.row import RowPattern
from src.patterns.spiral import SpiralPattern
from src.patterns.split import SplitBlockPattern, SplitRowPattern

__all__ = [
    "BrickPattern",
    "ColumnStackPattern",
    "FullInterlockPattern",
    "HybridPinwheelPattern",
    "PartialInterlockPattern",
    "PatternBase",
    "PatternRegistry",
    "PinwheelPattern",
    "RowPattern",
    "SpiralPattern",
    "SplitBlockPattern",
    "SplitRowPattern",
]
