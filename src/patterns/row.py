"""Row pattern — alternating layers offset by half a box width along Y for stability."""

import math

from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class RowPattern(PatternBase):
    """Row: even layers are a normal column grid; odd layers shifted by box_width/2 along Y.

    The half-width Y offset lets each odd-layer box bridge two even-layer boxes
    along the width axis, improving lateral stability in the Y direction.
    All boxes use FLAT orientation. Pallet is centered at origin.
    """

    @property
    def name(self) -> str:
        return "Row"

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _odd_layer_rows(self, box_width_mm: float, pallet_width_mm: float) -> int:
        """Number of rows that fit on odd (Y-offset) layers.

        The first row centre is shifted +box_width/2 from the normal start, so the
        available pallet span for row centres is reduced by box_width/2 at the bottom.
        We count how many box-width steps fit starting from the shifted origin.

        Start Y from pallet bottom edge: box_width (= half_box + half_box offset)
        Last centre must satisfy: start + (rows-1)*box_width + half_box <= pallet_width
        => rows <= (pallet_width - half_box) / box_width
        """
        half_box = box_width_mm / 2
        return math.floor((pallet_width_mm - half_box) / box_width_mm)

    def _even_layer_placements(
        self,
        cols: int,
        rows: int,
        pallet_l_m: float,
        pallet_w_m: float,
        box_l_m: float,
        box_w_m: float,
        z_bottom: float,
        layer: int,
    ) -> list[BoxPlacement]:
        """Build a normal (unshifted) grid for even layers."""
        placements: list[BoxPlacement] = []
        for row in range(rows):
            for col in range(cols):
                x = -pallet_l_m / 2 + box_l_m / 2 + col * box_l_m
                y = -pallet_w_m / 2 + box_w_m / 2 + row * box_w_m
                placements.append(
                    BoxPlacement(
                        x_m=x,
                        y_m=y,
                        z_bottom_m=z_bottom,
                        orientation="FLAT",
                        layer=layer,
                    )
                )
        return placements

    def _odd_layer_placements(
        self,
        cols: int,
        rows_odd: int,
        pallet_l_m: float,
        pallet_w_m: float,
        box_l_m: float,
        box_w_m: float,
        z_bottom: float,
        layer: int,
    ) -> list[BoxPlacement]:
        """Build a Y-shifted grid for odd layers.

        The shift is +box_w_m/2 relative to the even-layer start position.
        Even-layer start_y = -pallet_w_m/2 + box_w_m/2
        Odd-layer  start_y = even_start_y + box_w_m/2 = -pallet_w_m/2 + box_w_m
        """
        start_y = -pallet_w_m / 2 + box_w_m  # center-origin + half-box Y offset
        placements: list[BoxPlacement] = []
        for row in range(rows_odd):
            for col in range(cols):
                x = -pallet_l_m / 2 + box_l_m / 2 + col * box_l_m
                y = start_y + row * box_w_m
                placements.append(
                    BoxPlacement(
                        x_m=x,
                        y_m=y,
                        z_bottom_m=z_bottom,
                        orientation="FLAT",
                        layer=layer,
                    )
                )
        return placements

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate row-pattern placements.

        Even layers: standard column grid (FLAT).
        Odd layers: same grid shifted +box_width/2 along Y (FLAT).

        Args:
            box: Box dimensions (stored in mm).
            pallet: Pallet dimensions and constraints.
            max_layers: Soft layer limit; hard limit from max_height_mm.

        Returns:
            PatternResult with placements for all layers.

        Raises:
            PatternError: If box does not fit on pallet or no layers fit.
        """
        if not self.validate_feasibility(box, pallet):
            raise PatternError(
                f"Box {box.length_mm}x{box.width_mm} doesn't fit on pallet "
                f"{pallet.length_mm}x{pallet.width_mm}"
            )

        actual_layers = self._max_layers_for_height(box, pallet, max_layers)
        if actual_layers == 0:
            raise PatternError("No layers fit within height constraint")

        cols = self._boxes_per_row(box.length_mm, pallet.length_mm)
        rows_even = self._boxes_per_row(box.width_mm, pallet.width_mm)
        rows_odd = self._odd_layer_rows(box.width_mm, pallet.width_mm)

        pallet_l_m = pallet.length_mm / 1000
        pallet_w_m = pallet.width_mm / 1000
        box_l_m = box.length_mm / 1000
        box_w_m = box.width_mm / 1000

        placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            if layer % 2 == 0:
                layer_placements = self._even_layer_placements(
                    cols, rows_even, pallet_l_m, pallet_w_m, box_l_m, box_w_m, z_bottom, layer
                )
            else:
                layer_placements = self._odd_layer_placements(
                    cols, rows_odd, pallet_l_m, pallet_w_m, box_l_m, box_w_m, z_bottom, layer
                )
            placements.extend(layer_placements)
            boxes_per_layer.append(len(layer_placements))

        utilization = self._calculate_utilization(placements, box, pallet)
        return PatternResult(
            pattern_name=self.name,
            placements=placements,
            boxes_per_layer=boxes_per_layer,
            utilization=utilization,
        )
