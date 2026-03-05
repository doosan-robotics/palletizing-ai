"""Box placement and pattern result models."""

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class BoxPlacement(BaseModel):
    """Single box placement coordinates in meters."""

    x_m: float = Field(description="MuJoCo center X in meters")
    y_m: float = Field(description="MuJoCo center Y in meters")
    z_bottom_m: float = Field(description="Box bottom face Z in meters")
    orientation: Literal["FLAT", "ROTATED_90"] = "FLAT"
    layer: int = Field(ge=0, description="0-indexed layer number")

    def z_center_m(self, box_half_height_m: float) -> float:
        """Calculate box center Z for MuJoCo body pos."""
        return self.z_bottom_m + box_half_height_m


class PatternResult(BaseModel):
    """Complete pattern generation result."""

    pattern_name: str
    placements: list[BoxPlacement]
    boxes_per_layer: list[int] = Field(description="Variable box count per layer")
    total_boxes: int = 0
    num_layers: int = 0
    utilization: float = Field(ge=0, le=1, default=0.0, description="Area utilization 0.0-1.0")

    @model_validator(mode="after")
    def auto_calculate_totals(self) -> "PatternResult":
        """Auto-calculate total_boxes and num_layers from data when not explicitly set."""
        if self.total_boxes == 0 and self.placements:
            self.total_boxes = len(self.placements)
        if self.num_layers == 0 and self.boxes_per_layer:
            self.num_layers = len(self.boxes_per_layer)
        return self
