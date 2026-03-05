"""Stability test result and configuration models."""

from typing import Literal

from pydantic import BaseModel, Field


class ShakeConfig(BaseModel):
    """Configuration for shake vibration test."""

    frequency_x_hz: float = Field(default=2.0, gt=0, description="X-axis vibration frequency")
    frequency_y_hz: float = Field(default=2.0, gt=0, description="Y-axis vibration frequency")
    amplitude_start_n: float = Field(
        default=5.0, ge=0, description="Starting force amplitude in Newtons"
    )
    amplitude_end_n: float = Field(
        default=25.0, gt=0, description="Ending force amplitude in Newtons"
    )
    amplitude_steps: int = Field(default=10, ge=1, description="Number of amplitude sweep steps")
    duration_per_step_s: float = Field(
        default=1.0, gt=0, description="Duration per amplitude step in seconds"
    )


class StabilityResult(BaseModel):
    """Result of a single stability test (drop, shake, or tilt)."""

    test_type: Literal["shake", "tilt"]
    max_displacement_mm: float = Field(ge=0, description="Maximum box displacement in mm")
    mean_displacement_mm: float = Field(ge=0, description="Mean box displacement in mm")
    max_rotation_deg: float = Field(ge=0, description="Maximum rotation angle in degrees")
    toppled_count: int = Field(ge=0, description="Number of toppled boxes")
    total_boxes: int = Field(ge=0, description="Total number of boxes tested")
    survived_count: int = Field(ge=0, description="Number of surviving boxes")
    per_box_displacement_mm: dict[str, float] = Field(default_factory=dict)
    per_box_rotation_deg: dict[str, float] = Field(default_factory=dict)
    toppled_boxes: list[str] = Field(default_factory=list)
    duration_s: float = Field(ge=0, description="Test duration in seconds")
    topple_threshold_n: float | None = Field(
        default=None,
        description=(
            "Shake force amplitude (N) at which the first topple was detected. "
            "None means no topple occurred across all amplitude steps."
        ),
    )
