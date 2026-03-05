"""Box placement and orientation calculator for palletizing patterns.

Provides reusable geometry helpers that all pattern generators share:
grid counting, best-orientation selection, coordinate generation,
and pinwheel unit tiling.

All public functions work in **millimeters** for counting and **meters** for
coordinates (matching the project convention of mm storage → m placement).
"""

from src.models.box import Box
from src.models.pallet import Pallet


# ---------------------------------------------------------------------------
# Grid helpers
# ---------------------------------------------------------------------------


def grid_count(
    box_l_mm: float, box_w_mm: float, pallet_l_mm: float, pallet_w_mm: float
) -> tuple[int, int]:
    """Return (cols, rows) when placing boxes of size (box_l, box_w) on pallet.

    'cols' runs along pallet length, 'rows' along pallet width.
    """
    cols = int(pallet_l_mm // box_l_mm)
    rows = int(pallet_w_mm // box_w_mm)
    return cols, rows


def grid_total(box: Box, pallet: Pallet, orientation: str) -> int:
    """Total box count for a full grid layer in the given orientation."""
    if orientation == "FLAT":
        c, r = grid_count(box.length_mm, box.width_mm, pallet.length_mm, pallet.width_mm)
    else:
        c, r = grid_count(box.width_mm, box.length_mm, pallet.length_mm, pallet.width_mm)
    return c * r


def best_orientation(box: Box, pallet: Pallet) -> str:
    """Return 'FLAT' or 'ROTATED_90' — whichever fits more boxes per layer.

    Ties go to FLAT (no rotation needed).
    """
    flat = grid_total(box, pallet, "FLAT")
    rot = grid_total(box, pallet, "ROTATED_90")
    return "ROTATED_90" if rot > flat else "FLAT"


def alternate_orientation(orientation: str) -> str:
    """Return the opposite orientation."""
    return "ROTATED_90" if orientation == "FLAT" else "FLAT"


# ---------------------------------------------------------------------------
# Coordinate generation
# ---------------------------------------------------------------------------


def grid_positions(
    box: Box,
    pallet: Pallet,
    orientation: str,
    origin_x: float = 0.0,
    origin_y: float = 0.0,
    region_l_mm: float | None = None,
    region_w_mm: float | None = None,
) -> list[tuple[float, float, str]]:
    """Generate center (x_m, y_m, orientation) for every box in a grid layer.

    The grid is placed on a region starting at (origin_x, origin_y) in meters.
    By default the region is the full pallet centered at the world origin.

    Args:
        box: Box dimensions (mm).
        pallet: Pallet dimensions (mm) — used for default region size.
        orientation: 'FLAT' or 'ROTATED_90'.
        origin_x: Left edge of the placement region (meters).
        origin_y: Bottom edge of the placement region (meters).
        region_l_mm: Region length in mm (default: pallet.length_mm).
        region_w_mm: Region width in mm (default: pallet.width_mm).

    Returns:
        List of (x_m, y_m, orientation) tuples — box center positions.
    """
    rl = region_l_mm if region_l_mm is not None else pallet.length_mm
    rw = region_w_mm if region_w_mm is not None else pallet.width_mm

    if orientation == "FLAT":
        step_x = box.length_mm / 1000
        step_y = box.width_mm / 1000
        cols, rows = grid_count(box.length_mm, box.width_mm, rl, rw)
    else:
        step_x = box.width_mm / 1000
        step_y = box.length_mm / 1000
        cols, rows = grid_count(box.width_mm, box.length_mm, rl, rw)

    result: list[tuple[float, float, str]] = []
    for row in range(rows):
        for col in range(cols):
            x = origin_x + step_x / 2 + col * step_x
            y = origin_y + step_y / 2 + row * step_y
            result.append((x, y, orientation))
    return result


def full_layer_positions(
    box: Box, pallet: Pallet, orientation: str
) -> list[tuple[float, float, str]]:
    """Generate positions for a full-pallet grid layer (pallet centered at origin)."""
    pallet_l_m = pallet.length_mm / 1000
    pallet_w_m = pallet.width_mm / 1000
    return grid_positions(
        box,
        pallet,
        orientation,
        origin_x=-pallet_l_m / 2,
        origin_y=-pallet_w_m / 2,
    )


# ---------------------------------------------------------------------------
# Pinwheel unit helpers
# ---------------------------------------------------------------------------


def pinwheel_unit_size_m(box: Box) -> float:
    """Side length of one pinwheel unit tile in meters.

    Unit is a square of (box_length + box_width).
    """
    return (box.length_mm + box.width_mm) / 1000


def pinwheel_unit_offsets(box: Box, rotated: bool = False) -> list[tuple[float, float, str]]:
    """Return 4 (dx_m, dy_m, orientation) offsets from the unit's bottom-left corner.

    A pinwheel unit arranges 4 boxes in a spiral around a center gap::

        +-----+--+
        |  1  | 2|        Box 1: FLAT      (top-left)
        |     |  |        Box 2: ROTATED_90 (top-right)
        +--+--+  |        Box 3: FLAT      (bottom-right)
        |  |  +--+        Box 4: ROTATED_90 (bottom-left)
        | 4|  3  |
        |  |     |
        +--+-----+

    Unit size S = L_m + W_m.
    Center gap = (L_m - W_m)² (empty if box is square).

    Args:
        box: Box dimensions.
        rotated: If True, swap all orientations (for layer alternation).

    Returns:
        List of 4 (dx, dy, orientation) tuples relative to unit bottom-left.
    """
    l_m = box.length_mm / 1000
    w_m = box.width_mm / 1000

    if not rotated:
        # Standard pinwheel: 4 boxes in spiral (FLAT/ROT90 alternating)
        #   Box 1 (FLAT):      top-left   [0, L]   × [L, L+W]
        #   Box 2 (ROTATED_90): top-right  [L, L+W] × [W, W+L]
        #   Box 3 (FLAT):      bot-right  [W, W+L] × [0, W]
        #   Box 4 (ROTATED_90): bot-left   [0, W]   × [0, L]
        return [
            (l_m / 2, l_m + w_m / 2, "FLAT"),
            (l_m + w_m / 2, w_m + l_m / 2, "ROTATED_90"),
            (w_m + l_m / 2, w_m / 2, "FLAT"),
            (w_m / 2, l_m / 2, "ROTATED_90"),
        ]
    else:
        # Rotated pinwheel: orientations swapped at matching positions
        #   Box 1 (ROTATED_90): top-left   [0, W]   × [W, W+L]
        #   Box 2 (FLAT):      top-right  [W, W+L] × [L, L+W]
        #   Box 3 (ROTATED_90): bot-right  [L, L+W] × [0, L]
        #   Box 4 (FLAT):      bot-left   [0, L]   × [0, W]
        return [
            (w_m / 2, w_m + l_m / 2, "ROTATED_90"),
            (w_m + l_m / 2, l_m + w_m / 2, "FLAT"),
            (l_m + w_m / 2, l_m / 2, "ROTATED_90"),
            (l_m / 2, w_m / 2, "FLAT"),
        ]


def pinwheel_layer_positions(
    box: Box, pallet: Pallet, rotated: bool = False
) -> list[tuple[float, float, str]]:
    """Tile pinwheel units across the pallet and return all box positions.

    Args:
        box: Box dimensions.
        pallet: Pallet dimensions.
        rotated: If True, use rotated pinwheel units (for layer alternation).

    Returns:
        List of (x_m, y_m, orientation) for all boxes in the layer.
    """
    s_m = pinwheel_unit_size_m(box)
    pallet_l_m = pallet.length_mm / 1000
    pallet_w_m = pallet.width_mm / 1000

    units_x = int(pallet.length_mm // (box.length_mm + box.width_mm))
    units_y = int(pallet.width_mm // (box.length_mm + box.width_mm))

    offsets = pinwheel_unit_offsets(box, rotated=rotated)

    positions: list[tuple[float, float, str]] = []
    for uy in range(units_y):
        for ux in range(units_x):
            base_x = -pallet_l_m / 2 + ux * s_m
            base_y = -pallet_w_m / 2 + uy * s_m
            for dx, dy, ori in offsets:
                positions.append((base_x + dx, base_y + dy, ori))

    return positions


# ---------------------------------------------------------------------------
# Remaining-space filler (for hybrid pinwheel / custom mixed)
# ---------------------------------------------------------------------------


def fill_remaining_space(
    box: Box,
    pallet: Pallet,
    existing: list[tuple[float, float, str]],
) -> list[tuple[float, float, str]]:
    """Try to fit extra boxes in gaps left by an existing layout.

    Scans candidate positions along X and Y center strips and pallet
    edges, testing both orientations. Uses overlap detection.

    Args:
        box: Box dimensions.
        pallet: Pallet dimensions.
        existing: Already-placed (x_m, y_m, orientation) positions.

    Returns:
        Additional (x_m, y_m, orientation) positions (may be empty).
    """
    half_l = pallet.length_mm / 2000
    half_w = pallet.width_mm / 2000
    l_m = box.length_mm / 1000
    w_m = box.width_mm / 1000

    all_placed = list(existing)
    filler: list[tuple[float, float, str]] = []

    def _size_of(ori: str) -> tuple[float, float]:
        return (l_m, w_m) if ori == "FLAT" else (w_m, l_m)

    def _overlaps(cx: float, cy: float, sx: float, sy: float) -> bool:
        for px, py, po in all_placed:
            esx, esy = _size_of(po)
            if abs(cx - px) < (sx + esx) / 2 - 1e-9 and abs(cy - py) < (sy + esy) / 2 - 1e-9:
                return True
        return False

    def _in_bounds(cx: float, cy: float, sx: float, sy: float) -> bool:
        return (
            cx - sx / 2 >= -half_l - 1e-9
            and cx + sx / 2 <= half_l + 1e-9
            and cy - sy / 2 >= -half_w - 1e-9
            and cy + sy / 2 <= half_w + 1e-9
        )

    def _try_place(cx: float, cy: float, ori: str) -> bool:
        sx, sy = _size_of(ori)
        if _in_bounds(cx, cy, sx, sy) and not _overlaps(cx, cy, sx, sy):
            filler.append((cx, cy, ori))
            all_placed.append((cx, cy, ori))
            return True
        return False

    # Scan along X (full pallet width) trying both orientations
    for ori in ["FLAT", "ROTATED_90"]:
        sx, sy = _size_of(ori)
        x = -half_l + sx / 2
        while x <= half_l - sx / 2 + 1e-9:
            y = -half_w + sy / 2
            while y <= half_w - sy / 2 + 1e-9:
                _try_place(x, y, ori)
                y += sy
            x += sx

    return filler
