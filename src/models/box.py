"""Box data model for palletizing system.

Stores dimensions in mm (industry standard), provides conversion
methods for MuJoCo (meters, half-extents) and NiceGUI (meters, full-size).
"""

from pydantic import BaseModel, Field, model_validator


class Box(BaseModel):
    """Physical box parameters.

    Dimensions stored in mm. length_mm >= width_mm is guaranteed by validator.
    """

    length_mm: float = Field(gt=0, description="Box length in mm (longest side)")
    width_mm: float = Field(gt=0, description="Box width in mm")
    height_mm: float = Field(gt=0, description="Box height in mm")
    weight_kg: float = Field(gt=0, default=1.0, description="Box weight in kg")
    friction: float = Field(ge=0, le=1, default=0.5, description="Surface friction coefficient")
    cog_offset_mm: tuple[float, float, float] = Field(
        default=(0.0, 0.0, 0.0),
        description="Center of gravity offset from geometric center in mm (x, y, z)",
    )

    @model_validator(mode="after")
    def ensure_length_ge_width(self) -> "Box":
        """Guarantee length >= width by swapping if needed."""
        if self.length_mm < self.width_mm:
            self.length_mm, self.width_mm = self.width_mm, self.length_mm
        return self

    def to_meters(self) -> tuple[float, float, float]:
        """Convert dimensions to meters: (length_m, width_m, height_m)."""
        return (self.length_mm / 1000, self.width_mm / 1000, self.height_mm / 1000)

    def mujoco_half_size(self) -> tuple[float, float, float]:
        """MuJoCo box half-extents in meters: (hx, hy, hz)."""
        return (self.length_mm / 2000, self.width_mm / 2000, self.height_mm / 2000)

    def cog_offset_m(self) -> tuple[float, float, float]:
        """Center of gravity offset in meters: (x, y, z)."""
        return (
            self.cog_offset_mm[0] / 1000,
            self.cog_offset_mm[1] / 1000,
            self.cog_offset_mm[2] / 1000,
        )
