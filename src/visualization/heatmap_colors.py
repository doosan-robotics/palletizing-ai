"""Shared heatmap color constants and mapping for displacement visualization."""

# Displacement heatmap colors: blue -> red diverging palette (ColorBrewer RdBu).
# Colorblind-safe: distinguishable for deuteranopia, protanopia, and tritanopia.
HEATMAP_COLORS = [
    "#2166ac",  # bucket 0: safe (blue)
    "#67a9cf",  # bucket 1: low (light blue)
    "#fddbc7",  # bucket 2: moderate (light orange)
    "#ef8a62",  # bucket 3: high (orange)
    "#b2182b",  # bucket 4: critical (dark red)
]


def estimate_max_displacement(amplitude_n: float, weight_kg: float) -> float:
    """Estimate max expected displacement for dynamic heatmap scaling.

    Empirical formula from MuJoCo per-box forcing simulations.
    Scale factor 25 calibrated against 10N/10kg -> ~25mm observed displacement.
    """
    if weight_kg <= 0:
        return 4.0
    return max(4.0, amplitude_n / weight_kg * 25.0)


def displacement_to_color(disp_mm: float, max_expected_mm: float = 4.0) -> str:
    """Map displacement (mm) to heatmap color with dynamic scaling.

    Buckets are proportional to max_expected_mm:
    [0-20%, 20-40%, 40-60%, 60-80%, 80%+] of max_expected.
    Uses ColorBrewer RdBu diverging palette for colorblind accessibility.
    """
    if max_expected_mm <= 0:
        max_expected_mm = 4.0
    ratio = disp_mm / max_expected_mm
    idx = min(int(ratio * 5), len(HEATMAP_COLORS) - 1)
    return HEATMAP_COLORS[idx]


def dynamic_bucket_labels(max_expected_mm: float) -> list[str]:
    """Generate bucket labels for the given max expected displacement."""
    step = max_expected_mm / 5
    labels = []
    for i in range(5):
        lo = step * i
        if i == 4:
            labels.append(f"{lo:.1f}mm+")
        else:
            hi = step * (i + 1)
            labels.append(f"{lo:.1f}-{hi:.1f}mm")
    return labels
