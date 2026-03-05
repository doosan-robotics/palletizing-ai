"""Coordinate and unit conversion utilities.

CRITICAL: MuJoCo and NiceGUI both use Z-up. NO axis swap needed.
Only conversions: mm <-> meters, half-size <-> full-size, quaternion <-> matrix.
"""

import math


def mm_to_m(value_mm: float) -> float:
    """Convert millimeters to meters."""
    return value_mm / 1000.0


def m_to_mm(value_m: float) -> float:
    """Convert meters to millimeters."""
    return value_m * 1000.0


def mujoco_to_nicegui_box(
    hx: float,
    hy: float,
    hz: float,
) -> tuple[float, float, float]:
    """MuJoCo half-sizes -> NiceGUI Box(width, height, depth).

    Both Z-up, no axis swap. Just double for full-size.
    """
    return (2 * hx, 2 * hy, 2 * hz)


def quat_to_rotation_matrix(
    w: float,
    x: float,
    y: float,
    z: float,
) -> list[list[float]]:
    """Quaternion (w, x, y, z) -> 3x3 rotation matrix for NiceGUI Object3D.R."""
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]


def orientation_to_quat(
    orientation: str,
) -> tuple[float, float, float, float]:
    """Convert orientation string to MuJoCo quaternion (w, x, y, z).

    'FLAT' -> identity quaternion (no rotation).
    'ROTATED_90' -> 90 degrees around Z-axis.
    """
    if orientation == "FLAT":
        return (1.0, 0.0, 0.0, 0.0)
    if orientation == "ROTATED_90":
        s = math.sqrt(2) / 2
        return (s, 0.0, 0.0, s)
    raise ValueError(f"Unknown orientation: {orientation}")
