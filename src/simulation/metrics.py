"""Stability measurement utilities for palletizing simulation.

Reference: nvidia-doosan-umanoide/evaluation/metrics.py (Copy level)
Functions copied as-is. Only module docstring changed.
"""

import math


def compute_displacement(pos_initial: list[float], pos_current: list[float]) -> float:
    """Euclidean distance in mm between initial and current position."""
    dx = (pos_current[0] - pos_initial[0]) * 1000  # m to mm
    dy = (pos_current[1] - pos_initial[1]) * 1000
    dz = (pos_current[2] - pos_initial[2]) * 1000
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def compute_rotation_angle(quat_initial: list[float], quat_current: list[float]) -> float:
    """Angular displacement in degrees between two quaternions."""
    dot = sum(a * b for a, b in zip(quat_initial, quat_current))
    dot = max(-1.0, min(1.0, abs(dot)))
    angle_rad = 2.0 * math.acos(dot)
    return math.degrees(angle_rad)


def detect_topple(
    pos_initial: list[float],
    pos_current: list[float],
    quat_initial: list[float],
    quat_current: list[float],
    z_drop_ratio: float = 0.5,
    angle_threshold_deg: float = 45.0,
) -> bool:
    """Detect if an object has toppled using dual criteria.

    Toppled if EITHER:
    1. Z dropped below z_drop_ratio of initial height
    2. Rotation angle exceeds angle_threshold_deg
    """
    if pos_initial[2] > 0:
        z_ratio = pos_current[2] / pos_initial[2]
        if z_ratio < z_drop_ratio:
            return True
    angle = compute_rotation_angle(quat_initial, quat_current)
    if angle > angle_threshold_deg:
        return True
    return False


def compute_stability_score(
    topple_threshold_n: float,
    max_force_n: float = 10.0,
) -> float:
    """Normalize topple threshold to 0-1 score."""
    if max_force_n <= 0:
        return 0.0
    return min(1.0, topple_threshold_n / max_force_n)
