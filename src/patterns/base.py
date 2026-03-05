"""Base class for all palletizing pattern generators."""

from abc import ABC, abstractmethod
from src.exceptions import PatternError
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import BoxPlacement, PatternResult


class PatternBase(ABC):
    """Abstract base for pattern generation.

    All patterns must implement name property and generate method.
    Common utilities provided: feasibility check, boxes per row, utilization calc.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Pattern name for display and registry lookup."""
        ...

    @abstractmethod
    def generate(self, box: Box, pallet: Pallet, max_layers: int = 5) -> PatternResult:
        """Generate placements for this pattern.

        Args:
            box: Box dimensions (mm stored, but generate in meters)
            pallet: Pallet dimensions and constraints
            max_layers: Maximum number of layers (soft limit, hard limit is max_height_mm)

        Returns:
            PatternResult with all placements

        Raises:
            PatternError: If box doesn't fit on pallet at all
        """
        ...

    def validate_feasibility(self, box: Box, pallet: Pallet) -> bool:
        """Check if at least one box fits on the pallet.

        Returns True if feasible. FLAT or ROTATED_90 must fit.
        """
        # FLAT: length along X, width along Y
        flat_fits = box.length_mm <= pallet.length_mm and box.width_mm <= pallet.width_mm
        # ROTATED_90: width along X, length along Y
        rot_fits = box.width_mm <= pallet.length_mm and box.length_mm <= pallet.width_mm
        return flat_fits or rot_fits

    def _max_layers_for_height(self, box: Box, pallet: Pallet, max_layers: int) -> int:
        """Calculate actual max layers considering height constraint."""
        available_mm = pallet.max_height_mm - pallet.height_mm
        height_layers = int(available_mm // box.height_mm)
        return min(max_layers, max(height_layers, 0))

    def _boxes_per_row(self, box_dim_mm: float, pallet_dim_mm: float) -> int:
        """How many boxes fit along one dimension."""
        return int(pallet_dim_mm // box_dim_mm)

    def _calculate_utilization(
        self, placements: list[BoxPlacement], box: Box, pallet: Pallet
    ) -> float:
        """Calculate area utilization for one layer (0.0-1.0)."""
        if not placements:
            return 0.0
        # Count boxes in layer 0
        layer0 = [p for p in placements if p.layer == 0]
        if not layer0:
            return 0.0
        # Each box covers length_mm * width_mm regardless of orientation
        box_area_m2 = (box.length_mm / 1000) * (box.width_mm / 1000)
        total_area = len(layer0) * box_area_m2
        pallet_area = pallet.usable_area_m2()
        return min(total_area / pallet_area, 1.0)

    def _pallet_top_z(self, pallet: Pallet) -> float:
        """Pallet top surface Z in meters."""
        return pallet.height_mm / 1000

    def _layer_z_bottom(self, pallet: Pallet, box: Box, layer: int) -> float:
        """Z bottom for a given layer index."""
        return self._pallet_top_z(pallet) + layer * (box.height_mm / 1000)

    def _run_grid_layers(
        self,
        box: Box,
        pallet: Pallet,
        orientations: list[str],
    ) -> PatternResult:
        """Generate all layers from a list of per-layer orientations.

        Args:
            box: Box dimensions.
            pallet: Pallet dimensions.
            orientations: Orientation string per layer (length = layer count).

        Returns:
            PatternResult with all placements.
        """
        placements: list[BoxPlacement] = []
        boxes_per_layer: list[int] = []
        for layer, orientation in enumerate(orientations):
            z_bottom = self._layer_z_bottom(pallet, box, layer)
            layer_placements = self._generate_grid_layer(box, pallet, layer, z_bottom, orientation)
            placements.extend(layer_placements)
            boxes_per_layer.append(len(layer_placements))
        utilization = self._calculate_utilization(placements, box, pallet)
        return PatternResult(
            pattern_name=self.name,
            placements=placements,
            boxes_per_layer=boxes_per_layer,
            utilization=utilization,
        )

    def _generate_grid_layer(
        self,
        box: Box,
        pallet: Pallet,
        layer: int,
        z_bottom: float,
        orientation: str,
    ) -> list[BoxPlacement]:
        """Generate one full-grid layer of box placements.

        Args:
            box: Box dimensions.
            pallet: Pallet dimensions.
            layer: 0-indexed layer number for BoxPlacement.layer field.
            z_bottom: Z coordinate of box bottom face in meters.
            orientation: "FLAT" or "ROTATED_90".

        Returns:
            List of BoxPlacement for the layer (may be empty if nothing fits).
        """
        pallet_l_m = pallet.length_mm / 1000
        pallet_w_m = pallet.width_mm / 1000

        if orientation == "FLAT":
            step_x = box.length_mm / 1000
            step_y = box.width_mm / 1000
            cols = int(pallet.length_mm // box.length_mm)
            rows = int(pallet.width_mm // box.width_mm)
        else:  # ROTATED_90
            step_x = box.width_mm / 1000
            step_y = box.length_mm / 1000
            cols = int(pallet.length_mm // box.width_mm)
            rows = int(pallet.width_mm // box.length_mm)

        placements: list[BoxPlacement] = []
        for row in range(rows):
            for col in range(cols):
                x = -pallet_l_m / 2 + step_x / 2 + col * step_x
                y = -pallet_w_m / 2 + step_y / 2 + row * step_y
                placements.append(
                    BoxPlacement(
                        x_m=x,
                        y_m=y,
                        z_bottom_m=z_bottom,
                        orientation=orientation,
                        layer=layer,
                    )
                )
        return placements

    def _validate_generate(self, box: Box, pallet: Pallet, max_layers: int) -> int:
        """Validate box/pallet feasibility and return actual layer count.

        Raises:
            PatternError: If box does not fit or no layers fit within height.

        Returns:
            Actual number of layers that fit.
        """
        if not self.validate_feasibility(box, pallet):
            raise PatternError(
                f"Box {box.length_mm}x{box.width_mm}mm does not fit on "
                f"pallet {pallet.length_mm}x{pallet.width_mm}mm in any orientation."
            )

        actual_layers = self._max_layers_for_height(box, pallet, max_layers)
        if actual_layers == 0:
            raise PatternError(
                f"No layers fit within height constraint "
                f"(max_height_mm={pallet.max_height_mm}, box_height_mm={box.height_mm})."
            )
        return actual_layers
