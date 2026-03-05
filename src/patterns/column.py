"""Column Stack pattern — all layers identical grid, optimal single orientation."""

from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.placement_calc import best_orientation, full_layer_positions
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class ColumnStackPattern(PatternBase):
    """Column Stack: every layer is an identical rectangular grid.

    Automatically selects FLAT or ROTATED_90 — whichever orientation
    fits more boxes per layer — then repeats the same grid for all layers.
    Pallet is centered at origin; box centers are offset from (-L/2, -W/2).
    """

    @property
    def name(self) -> str:
        return "Column Stack"

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate column-stack placements with optimal orientation.

        Picks the orientation (FLAT or ROTATED_90) that maximizes box count
        per layer, then stacks identical layers.

        Args:
            box: Box dimensions (stored in mm).
            pallet: Pallet dimensions and constraints.
            max_layers: Soft layer limit; hard limit from max_height_mm.

        Returns:
            PatternResult with placements for all layers.

        Raises:
            PatternError: If box does not fit on pallet or no layers fit.
        """
        actual_layers = self._validate_generate(box, pallet, max_layers)

        orientation = best_orientation(box, pallet)
        layer0_positions = full_layer_positions(box, pallet, orientation)

        if not layer0_positions:
            raise PatternError("Column Stack produced zero boxes for layer 0.")

        placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            for x, y, ori in layer0_positions:
                placements.append(
                    BoxPlacement(
                        x_m=x,
                        y_m=y,
                        z_bottom_m=z_bottom,
                        orientation=ori,
                        layer=layer,
                    )
                )
            boxes_per_layer.append(len(layer0_positions))

        utilization = self._calculate_utilization(placements, box, pallet)
        return PatternResult(
            pattern_name=self.name,
            placements=placements,
            boxes_per_layer=boxes_per_layer,
            utilization=utilization,
        )
