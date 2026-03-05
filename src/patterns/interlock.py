"""Full and Partial Interlock palletizing patterns.

Full Interlock alternates FLAT/ROTATED_90 every layer for maximum stability.
Partial Interlock mixes FLAT and ROTATED_90 rows within each layer, shifting
the interlock position between layers.
"""

from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.placement_calc import best_orientation, alternate_orientation
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class FullInterlockPattern(PatternBase):
    """Full Interlock: even layers FLAT, odd layers ROTATED_90.

    Rotating orientation every layer creates interlocking between layers
    which significantly improves load stability.
    """

    @property
    def name(self) -> str:
        return "Full Interlock"

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate full interlock placements.

        Picks the best base orientation and alternates every layer.

        Args:
            box: Box dimensions (length >= width guaranteed).
            pallet: Pallet dimensions and height constraints.
            max_layers: Soft upper limit on layer count.

        Returns:
            PatternResult with alternating layers.

        Raises:
            PatternError: If box does not fit on pallet in any orientation,
                or if no layers fit within the height constraint.
        """
        actual_layers = self._validate_generate(box, pallet, max_layers)
        base = best_orientation(box, pallet)
        alt = alternate_orientation(base)
        orientations = [base if i % 2 == 0 else alt for i in range(actual_layers)]
        return self._run_grid_layers(box, pallet, orientations)


@PatternRegistry.register
class PartialInterlockPattern(PatternBase):
    """Partial Interlock: mixed FLAT/ROTATED_90 rows within each layer.

    Each layer has alternating row orientations (FLAT and ROTATED_90).
    Between layers, the starting orientation swaps so that interlock rows
    bridge the column seams of the layer below. This provides lateral
    stability while preserving some vertical compression strength.
    """

    @property
    def name(self) -> str:
        return "Partial Interlock"

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate partial interlock placements with mixed-row layers.

        Layer A: even rows use base orientation, odd rows use alternate.
        Layer B: even rows use alternate, odd rows use base.
        This creates cross-layer interlocking at row boundaries.

        Args:
            box: Box dimensions (length >= width guaranteed).
            pallet: Pallet dimensions and height constraints.
            max_layers: Soft upper limit on layer count.

        Returns:
            PatternResult with mixed-orientation layers.

        Raises:
            PatternError: If box does not fit on pallet in any orientation,
                or if no layers fit within the height constraint.
        """
        actual_layers = self._validate_generate(box, pallet, max_layers)
        base = best_orientation(box, pallet)
        alt = alternate_orientation(base)

        all_placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            # Swap starting orientation every layer
            even_ori = base if layer % 2 == 0 else alt
            odd_ori = alt if layer % 2 == 0 else base
            layer_placements = self._mixed_row_layer(
                box, pallet, layer, z_bottom, even_ori, odd_ori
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

    def _mixed_row_layer(
        self,
        box: Box,
        pallet: Pallet,
        layer: int,
        z_bottom: float,
        even_ori: str,
        odd_ori: str,
    ) -> list[BoxPlacement]:
        """Generate one layer with alternating row orientations.

        Rows stack along Y using a cursor. Even rows get even_ori,
        odd rows get odd_ori. Each orientation has a different step_y.
        """
        placements: list[BoxPlacement] = []
        pallet_l_m = pallet.length_mm / 1000
        pallet_w_m = pallet.width_mm / 1000
        y_cursor = -pallet_w_m / 2
        row_idx = 0

        while True:
            orientation = even_ori if row_idx % 2 == 0 else odd_ori
            if orientation == "FLAT":
                step_x = box.length_mm / 1000
                step_y = box.width_mm / 1000
                cols = int(pallet.length_mm // box.length_mm)
            else:
                step_x = box.width_mm / 1000
                step_y = box.length_mm / 1000
                cols = int(pallet.length_mm // box.width_mm)

            if y_cursor + step_y > pallet_w_m / 2 + 1e-9:
                break

            for col in range(cols):
                x = -pallet_l_m / 2 + step_x / 2 + col * step_x
                y = y_cursor + step_y / 2
                placements.append(
                    BoxPlacement(
                        x_m=x,
                        y_m=y,
                        z_bottom_m=z_bottom,
                        orientation=orientation,
                        layer=layer,
                    )
                )

            y_cursor += step_y
            row_idx += 1

        return placements
