"""Hybrid Pinwheel palletizing pattern.

Standard pinwheel tiling plus automatic gap-filling with extra boxes
in the center gaps and pallet edges for improved space utilization.
"""

from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.placement_calc import (
    fill_remaining_space,
    pinwheel_layer_positions,
)
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class HybridPinwheelPattern(PatternBase):
    """Hybrid Pinwheel: pinwheel tiling + gap-filler boxes.

    After laying down pinwheel units, scans the remaining pallet
    space and fills gaps with additional boxes in the best-fit
    orientation, improving area utilization over plain pinwheel.
    """

    @property
    def name(self) -> str:
        return "Hybrid Pinwheel"

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate hybrid pinwheel pattern placements.

        Args:
            box: Box dimensions.
            pallet: Pallet dimensions and constraints.
            max_layers: Maximum number of layers allowed.

        Returns:
            PatternResult with all placements.

        Raises:
            PatternError: If no boxes fit on the pallet.
        """
        actual_layers = self._validate_generate(box, pallet, max_layers)

        all_placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            rotated = layer % 2 == 1

            # Base pinwheel positions
            base_positions = pinwheel_layer_positions(box, pallet, rotated=rotated)

            # If pinwheel units don't fit, start with empty and let filler handle it
            if not base_positions:
                base_positions = []

            # Fill remaining gaps
            filler_positions = fill_remaining_space(box, pallet, base_positions)

            layer_placements: list[BoxPlacement] = []
            for x, y, ori in base_positions + filler_positions:
                layer_placements.append(
                    BoxPlacement(
                        x_m=x,
                        y_m=y,
                        z_bottom_m=z_bottom,
                        orientation=ori,
                        layer=layer,
                    )
                )

            if layer == 0 and not layer_placements:
                raise PatternError("Hybrid Pinwheel pattern produced zero boxes for layer 0.")

            all_placements.extend(layer_placements)
            boxes_per_layer.append(len(layer_placements))

        utilization = self._calculate_utilization(all_placements, box, pallet)
        return PatternResult(
            pattern_name=self.name,
            placements=all_placements,
            boxes_per_layer=boxes_per_layer,
            utilization=utilization,
        )
