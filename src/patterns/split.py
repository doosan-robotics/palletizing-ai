"""Split Row and Split Block palletizing patterns."""

from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.placement_calc import best_orientation, alternate_orientation
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class SplitRowPattern(PatternBase):
    """Split Row pattern: rows alternate FLAT/ROTATED_90 orientation along Y axis.

    Even rows use base orientation, odd rows use the alternate orientation.
    All layers are identical (no layer alternation) — the interlock comes
    from adjacent rows having perpendicular orientations.
    """

    @property
    def name(self) -> str:
        return "Split Row"

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate Split Row placements.

        Args:
            box: Box dimensions in mm.
            pallet: Pallet dimensions and constraints.
            max_layers: Maximum layers (capped by height constraint).

        Returns:
            PatternResult with all placements.

        Raises:
            PatternError: If no box fits in either orientation.
        """
        actual_layers = self._validate_generate(box, pallet, max_layers)

        base = best_orientation(box, pallet)
        alt = alternate_orientation(base)

        all_placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            layer_placements = self._split_row_layer(box, pallet, layer, z_bottom, base, alt)
            if not layer_placements:
                break
            all_placements.extend(layer_placements)
            boxes_per_layer.append(len(layer_placements))

        if not all_placements:
            raise PatternError("Split Row pattern produced no placements.")

        utilization = self._calculate_utilization(all_placements, box, pallet)
        return PatternResult(
            pattern_name=self.name,
            placements=all_placements,
            boxes_per_layer=boxes_per_layer,
            utilization=utilization,
        )

    def _split_row_layer(
        self,
        box: Box,
        pallet: Pallet,
        layer: int,
        z_bottom: float,
        even_ori: str,
        odd_ori: str,
    ) -> list[BoxPlacement]:
        """Generate one layer with alternating row orientations."""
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

            if cols == 0:
                y_cursor += step_y
                row_idx += 1
                continue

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


@PatternRegistry.register
class SplitBlockPattern(PatternBase):
    """Split Block pattern: pallet divided into two halves along X axis.

    Even layers: left half FLAT, right half ROTATED_90.
    Odd layers: left half ROTATED_90, right half FLAT.
    The alternation bridges the central seam between layers for stability.
    """

    @property
    def name(self) -> str:
        return "Split Block"

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate Split Block placements with layer alternation.

        Args:
            box: Box dimensions in mm.
            pallet: Pallet dimensions and constraints.
            max_layers: Maximum layers (capped by height constraint).

        Returns:
            PatternResult with all placements.

        Raises:
            PatternError: If no boxes fit in either half.
        """
        actual_layers = self._validate_generate(box, pallet, max_layers)

        base = best_orientation(box, pallet)
        alt = alternate_orientation(base)

        # Validate that at least one half produces boxes
        layer0 = self._split_block_layer(box, pallet, 0, 0.0, base, alt)
        if not layer0:
            raise PatternError("Split Block pattern produced no placements.")

        all_placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            # Swap halves every layer for cross-layer interlocking
            left_ori = base if layer % 2 == 0 else alt
            right_ori = alt if layer % 2 == 0 else base
            layer_placements = self._split_block_layer(
                box, pallet, layer, z_bottom, left_ori, right_ori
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

    def _split_block_layer(
        self,
        box: Box,
        pallet: Pallet,
        layer: int,
        z_bottom: float,
        left_ori: str,
        right_ori: str,
    ) -> list[BoxPlacement]:
        """Generate one layer with left/right block split.

        Left half: [−L/2, 0] uses left_ori.
        Right half: [0, +L/2] uses right_ori.
        """
        placements: list[BoxPlacement] = []
        pallet_l_m = pallet.length_mm / 1000
        pallet_w_m = pallet.width_mm / 1000
        half_pallet_mm = pallet.length_mm / 2

        for half_ori, start_x_m, region_l_mm in [
            (left_ori, -pallet_l_m / 2, half_pallet_mm),
            (right_ori, 0.0, half_pallet_mm),
        ]:
            if half_ori == "FLAT":
                step_x = box.length_mm / 1000
                step_y = box.width_mm / 1000
                cols = int(region_l_mm // box.length_mm)
                rows = int(pallet.width_mm // box.width_mm)
            else:
                step_x = box.width_mm / 1000
                step_y = box.length_mm / 1000
                cols = int(region_l_mm // box.width_mm)
                rows = int(pallet.width_mm // box.length_mm)

            for row in range(rows):
                for col in range(cols):
                    x = start_x_m + step_x / 2 + col * step_x
                    y = -pallet_w_m / 2 + step_y / 2 + row * step_y
                    placements.append(
                        BoxPlacement(
                            x_m=x,
                            y_m=y,
                            z_bottom_m=z_bottom,
                            orientation=half_ori,
                            layer=layer,
                        )
                    )

        return placements
