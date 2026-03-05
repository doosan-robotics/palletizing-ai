"""Pinwheel palletizing pattern.

Four boxes arranged in a spiral per unit tile, tiled across the pallet.
Each successive box is rotated 90° from the previous, forming a windmill
pattern with a center gap of (L-W)².
"""

from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.placement_calc import pinwheel_layer_positions
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class PinwheelPattern(PatternBase):
    """Pinwheel: 4-box spiral units tiled across the pallet.

    Each unit tile is a square of side (box_length + box_width).
    Inside the unit, 4 boxes are arranged in a rotating spiral::

        +-----+--+
        |  1  | 2|
        |FLAT |R |
        +--+--+  |
        |  |  +--+
        |R |  3  |
        | 4|FLAT |
        +--+-----+

    Even layers use the base arrangement, odd layers use a rotated
    arrangement where all orientations are swapped for cross-layer
    interlocking.
    """

    @property
    def name(self) -> str:
        return "Pinwheel"

    def _place_layer(self, box: Box, pallet: Pallet, layer: int) -> list[BoxPlacement]:
        """Generate one pinwheel layer."""
        z_bottom = self._layer_z_bottom(pallet, box, layer)
        rotated = layer % 2 == 1
        positions = pinwheel_layer_positions(box, pallet, rotated=rotated)
        return [
            BoxPlacement(
                x_m=x,
                y_m=y,
                z_bottom_m=z_bottom,
                orientation=ori,
                layer=layer,
            )
            for x, y, ori in positions
        ]

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate pinwheel pattern placements.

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
            layer_placements = self._place_layer(box, pallet, layer)
            # Fallback: if pinwheel units don't fit, use a full grid layer
            if not layer_placements:
                from src.patterns.placement_calc import best_orientation, full_layer_positions

                ori = best_orientation(box, pallet)
                z_bottom = self._layer_z_bottom(pallet, box, layer)
                for x, y, o in full_layer_positions(box, pallet, ori):
                    layer_placements.append(
                        BoxPlacement(
                            x_m=x,
                            y_m=y,
                            z_bottom_m=z_bottom,
                            orientation=o,
                            layer=layer,
                        )
                    )
            if layer == 0 and not layer_placements:
                raise PatternError(
                    "Pinwheel pattern produced zero boxes for layer 0. "
                    "Box may be too large relative to pallet."
                )
            all_placements.extend(layer_placements)
            boxes_per_layer.append(len(layer_placements))

        utilization = self._calculate_utilization(all_placements, box, pallet)
        return PatternResult(
            pattern_name=self.name,
            placements=all_placements,
            boxes_per_layer=boxes_per_layer,
            utilization=utilization,
        )
