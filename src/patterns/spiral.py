"""Spiral pattern — progressive offset per layer for shear-plane prevention."""

from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class SpiralPattern(PatternBase):
    """Spiral: each layer is a FLAT grid progressively offset by (dx, dy).

    Layer k is offset by (k * dx, k * dy) from the base grid position.
    dx = box_length / (4 * num_layers), dy = box_width / (4 * num_layers).
    After offsetting, boxes exceeding pallet bounds are removed.
    This creates a helical stack that resists shear failure.
    """

    @property
    def name(self) -> str:
        """Pattern name for display and registry lookup."""
        return "Spiral"

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate spiral placements.

        Each layer is a FLAT grid shifted by a cumulative (dx, dy) offset.
        Boxes that fall outside pallet bounds after the offset are discarded.

        Args:
            box: Box dimensions (stored in mm).
            pallet: Pallet dimensions and constraints.
            max_layers: Soft layer limit; hard limit from max_height_mm.

        Returns:
            PatternResult with placements for all layers.

        Raises:
            PatternError: If box does not fit on pallet, no layers fit, or
                the spiral offset removes all boxes from every layer.
        """
        actual_layers = self._validate_generate(box, pallet, max_layers)

        pallet_half_l = pallet.length_mm / 2000  # half pallet length in meters
        pallet_half_w = pallet.width_mm / 2000
        box_half_l = box.length_mm / 2000  # half box length in meters (FLAT)
        box_half_w = box.width_mm / 2000

        # Progressive offset per layer (zero offset when only one layer)
        if actual_layers > 1:
            dx = (box.length_mm / 1000) / (4 * actual_layers)
            dy = (box.width_mm / 1000) / (4 * actual_layers)
        else:
            dx = 0.0
            dy = 0.0

        all_placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            base_placements = self._generate_grid_layer(box, pallet, layer, z_bottom, "FLAT")

            offset_x = layer * dx
            offset_y = layer * dy

            layer_placements: list[BoxPlacement] = []
            for p in base_placements:
                new_x = p.x_m + offset_x
                new_y = p.y_m + offset_y

                # Discard boxes whose edges exceed pallet bounds after offset
                within_x = (
                    new_x - box_half_l >= -pallet_half_l - 1e-9
                    and new_x + box_half_l <= pallet_half_l + 1e-9
                )
                within_y = (
                    new_y - box_half_w >= -pallet_half_w - 1e-9
                    and new_y + box_half_w <= pallet_half_w + 1e-9
                )
                if within_x and within_y:
                    layer_placements.append(
                        BoxPlacement(
                            x_m=new_x,
                            y_m=new_y,
                            z_bottom_m=z_bottom,
                            orientation="FLAT",
                            layer=layer,
                        )
                    )

            all_placements.extend(layer_placements)
            boxes_per_layer.append(len(layer_placements))

        if not all_placements:
            raise PatternError("Spiral offset removed all boxes from pallet bounds")

        utilization = self._calculate_utilization(all_placements, box, pallet)
        return PatternResult(
            pattern_name=self.name,
            placements=all_placements,
            boxes_per_layer=boxes_per_layer,
            utilization=utilization,
        )
