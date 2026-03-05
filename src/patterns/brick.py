"""Brick pattern — alternating layers offset by half a box length for stability."""

import math

from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult
from src.patterns.base import PatternBase
from src.patterns.registry import PatternRegistry


@PatternRegistry.register
class BrickPattern(PatternBase):
    """Brick: even layers are a normal column grid; odd layers are shifted by box_length/2.

    The half-length X offset lets each odd-layer box bridge two even-layer boxes,
    mimicking traditional bricklaying and improving lateral stability.
    All boxes use FLAT orientation. Pallet is centered at origin.
    """

    @property
    def name(self) -> str:
        return "Brick"

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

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

    def _odd_layer_cols(self, box_length_mm: float, pallet_length_mm: float) -> int:
        """Number of boxes that fit on odd (offset) layers.

        The first box center is shifted +box_length/2 from the normal start, so the
        available pallet span for box centers is reduced by box_length/2 on the left.
        We count how many box-length steps fit starting from the shifted origin.

        Available centre-to-centre span: pallet_length - box_length/2
        cols = floor((pallet_length - box_length/2) / box_length) + 1
              but only if the rightmost box centre is still within ±pallet_length/2.
        """
        half_box = box_length_mm / 2
        # First centre X in mm (relative to pallet left edge):  half_box + half_box = box_length
        # Last  centre X in mm: half_box + (cols-1)*box_length + half_box <= pallet_length
        # => (cols-1)*box_length <= pallet_length - 2*half_box = pallet_length - box_length
        # => cols <= (pallet_length - box_length) / box_length + 1 = pallet_length / box_length
        # That is the same as even-layer cols. But the *rightmost box right edge* check:
        # right_edge = shift + col*box_length + half_box (from pallet left edge)
        #            = half_box + (cols-1)*box_length + half_box
        # Must be <= pallet_length, which gives same formula.
        # However for the offset the X start (from pallet left edge) is box_length, not half_box:
        # right_edge of last box = box_length + (cols-1)*box_length + half_box
        #                        = cols*box_length + half_box
        # Must be <= pallet_length  =>  cols <= (pallet_length - half_box) / box_length
        return math.floor((pallet_length_mm - half_box) / box_length_mm)

    def _odd_layer_placements(
        self,
        cols_odd: int,
        rows: int,
        pallet_l_m: float,
        pallet_w_m: float,
        box_l_m: float,
        box_w_m: float,
        z_bottom: float,
        layer: int,
    ) -> list[BoxPlacement]:
        """Build an X-shifted grid for odd layers.

        The shift is +box_l_m/2 relative to the even-layer start position.
        Even-layer start_x = -pallet_l_m/2 + box_l_m/2
        Odd-layer  start_x = even_start_x + box_l_m/2 = -pallet_l_m/2 + box_l_m
        """
        start_x = -pallet_l_m / 2 + box_l_m  # center-origin + half-box offset
        placements: list[BoxPlacement] = []
        for row in range(rows):
            for col in range(cols_odd):
                x = start_x + col * box_l_m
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

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate brick-pattern placements.

        Even layers: standard column grid (FLAT).
        Odd layers: same grid shifted +box_length/2 along X (FLAT).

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

        cols_even = self._boxes_per_row(box.length_mm, pallet.length_mm)
        rows = self._boxes_per_row(box.width_mm, pallet.width_mm)
        cols_odd = self._odd_layer_cols(box.length_mm, pallet.length_mm)

        pallet_l_m = pallet.length_mm / 1000
        pallet_w_m = pallet.width_mm / 1000
        box_l_m = box.length_mm / 1000
        box_w_m = box.width_mm / 1000

        placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []

        for layer in range(actual_layers):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            if layer == 0:
                # First layer on pallet: full grid, always stable
                layer_placements = self._even_layer_placements(
                    cols_even, rows, pallet_l_m, pallet_w_m, box_l_m, box_w_m, z_bottom, layer
                )
            elif layer % 2 == 0:
                # Even layers above first: use cols_odd to avoid overhang
                layer_placements = self._even_layer_placements(
                    cols_odd, rows, pallet_l_m, pallet_w_m, box_l_m, box_w_m, z_bottom, layer
                )
            else:
                layer_placements = self._odd_layer_placements(
                    cols_odd, rows, pallet_l_m, pallet_w_m, box_l_m, box_w_m, z_bottom, layer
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
