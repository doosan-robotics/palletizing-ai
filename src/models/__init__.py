"""Pydantic v2 data models — single source of truth for all schemas."""

from src.models.box import Box
from src.models.common import PipelineStageResult
from src.models.pallet import (
    PALLET_PRESET_INFO,
    PALLET_PRESETS,
    Pallet,
    PalletType,
    get_canonical_presets,
    get_preset_label,
)
from src.models.placement import BoxPlacement, PatternResult
from src.models.stability import ShakeConfig, StabilityResult
from src.models.state import PatternScore, PipelineStatus, SessionState

__all__ = [
    "Box",
    "BoxPlacement",
    "PALLET_PRESET_INFO",
    "PALLET_PRESETS",
    "Pallet",
    "PalletType",
    "get_canonical_presets",
    "get_preset_label",
    "PatternResult",
    "PatternScore",
    "PipelineStageResult",
    "PipelineStatus",
    "SessionState",
    "ShakeConfig",
    "StabilityResult",
]
