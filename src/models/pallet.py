"""Pallet data model with industry standard presets.

Includes real-world pallet specifications from EUR/EPAL, GMA, ISO 6780,
JIS, KS, and AS standards.
"""

from typing import Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Pallet type literal — all recognized preset keys + CUSTOM
# ---------------------------------------------------------------------------
PalletType = Literal[
    # European Standards (EUR/EPAL, UNE-EN 13698)
    "EUR_1",  # 1200x800  — Most common worldwide (~500M in circulation)
    "EUR_2",  # 1200x1000 — Industrial / automotive
    "EUR_3",  # 1000x1200 — Reverse EUR_2, racking-compatible
    "EUR_6",  # 800x600   — Retail half-pallet
    # North America
    "GMA",  # 1219x1016 (48"x40") — Dominant in US/Canada/Mexico
    # Asia-Pacific
    "ASIA_1100",  # 1100x1100 — Japan (JIS T11) / Korea (KS T 0002)
    "ASIA_1200",  # 1200x1000 — Japan (JIS T12) / China (GB/T) / ASEAN
    # Oceania
    "AU",  # 1165x1165 — Australian Standard (AS 4068)
    # North America / UK
    "NA_INDUSTRIAL",  # 1067x1067 (42"x42") — Telecom, drums, chemicals
    # Backward-compatible aliases
    "EUR",  # = EUR_1
    "ISO",  # = ASIA_1200 footprint (ISO 6780 size 2: 1000x1200)
    "HALF_EUR",  # = EUR_6
    # User-defined
    "CUSTOM",
]


# ---------------------------------------------------------------------------
# Preset specifications — dimensions in mm, weight in kg
# ---------------------------------------------------------------------------
PALLET_PRESETS: dict[str, dict] = {
    # ── European Standards (EUR/EPAL) ──────────────────────────────────────
    "EUR_1": {
        "length_mm": 1200,
        "width_mm": 800,
        "height_mm": 144,
        "max_height_mm": 1800,
        "max_weight_kg": 1500,
    },
    "EUR_2": {
        "length_mm": 1200,
        "width_mm": 1000,
        "height_mm": 162,
        "max_height_mm": 1800,
        "max_weight_kg": 1250,
    },
    "EUR_3": {
        "length_mm": 1000,
        "width_mm": 1200,
        "height_mm": 144,
        "max_height_mm": 1800,
        "max_weight_kg": 1500,
    },
    "EUR_6": {
        "length_mm": 800,
        "width_mm": 600,
        "height_mm": 144,
        "max_height_mm": 1500,
        "max_weight_kg": 750,
    },
    # ── North America ──────────────────────────────────────────────────────
    "GMA": {
        "length_mm": 1219,
        "width_mm": 1016,
        "height_mm": 150,
        "max_height_mm": 1800,
        "max_weight_kg": 2090,
    },
    # ── Asia-Pacific ───────────────────────────────────────────────────────
    "ASIA_1100": {
        "length_mm": 1100,
        "width_mm": 1100,
        "height_mm": 150,
        "max_height_mm": 1800,
        "max_weight_kg": 1500,
    },
    "ASIA_1200": {
        "length_mm": 1200,
        "width_mm": 1000,
        "height_mm": 150,
        "max_height_mm": 1800,
        "max_weight_kg": 1500,
    },
    # ── Oceania ────────────────────────────────────────────────────────────
    "AU": {
        "length_mm": 1165,
        "width_mm": 1165,
        "height_mm": 150,
        "max_height_mm": 1800,
        "max_weight_kg": 2000,
    },
    # ── North America / UK ─────────────────────────────────────────────────
    "NA_INDUSTRIAL": {
        "length_mm": 1067,
        "width_mm": 1067,
        "height_mm": 150,
        "max_height_mm": 1800,
        "max_weight_kg": 2000,
    },
    # ── Backward-compatible aliases (kept for existing code) ───────────────
    "EUR": {
        "length_mm": 1200,
        "width_mm": 800,
        "height_mm": 144,
        "max_height_mm": 1800,
        "max_weight_kg": 1500,
    },
    "ISO": {
        "length_mm": 1200,
        "width_mm": 1000,
        "height_mm": 144,
        "max_height_mm": 1800,
        "max_weight_kg": 2000,
    },
    "HALF_EUR": {
        "length_mm": 800,
        "width_mm": 600,
        "height_mm": 144,
        "max_height_mm": 1500,
        "max_weight_kg": 750,
    },
}


# ---------------------------------------------------------------------------
# Display metadata for UI — keyed by canonical preset name
# ---------------------------------------------------------------------------
PALLET_PRESET_INFO: dict[str, dict[str, str]] = {
    "EUR_1": {
        "display_name": "EUR 1 (EPAL)",
        "description": "1200×800mm — Europe standard, most common worldwide",
        "region": "Europe",
        "standard": "UNE-EN 13698 / EPAL",
    },
    "EUR_2": {
        "display_name": "EUR 2 (EPAL)",
        "description": "1200×1000mm — Industrial & automotive",
        "region": "Europe",
        "standard": "UNE-EN 13698 / EPAL",
    },
    "EUR_3": {
        "display_name": "EUR 3 (EPAL)",
        "description": "1000×1200mm — Racking-compatible (rotated EUR 2)",
        "region": "Europe",
        "standard": "UNE-EN 13698 / EPAL",
    },
    "EUR_6": {
        "display_name": "EUR 6 (Half-pallet)",
        "description": "800×600mm — Retail & in-store promotions",
        "region": "Europe",
        "standard": "UNE-EN 13698 / EPAL",
    },
    "GMA": {
        "display_name": "GMA (48×40 in)",
        "description": "1219×1016mm — North American standard",
        "region": "North America",
        "standard": "GMA / ISO 6780 size 1",
    },
    "ASIA_1100": {
        "display_name": "Asia 1100×1100",
        "description": "1100×1100mm — Japan (JIS T11) / Korea (KS)",
        "region": "Asia",
        "standard": "JIS Z 1408 (T11) / KS T 0002 / ISO 6780 size 4",
    },
    "ASIA_1200": {
        "display_name": "Asia 1200×1000",
        "description": "1200×1000mm — Japan (JIS T12) / China / ASEAN",
        "region": "Asia",
        "standard": "JIS Z 1408 (T12) / GB/T 15234 / ISO 6780 size 2",
    },
    "AU": {
        "display_name": "Australian (AS 4068)",
        "description": "1165×1165mm — Australia & New Zealand",
        "region": "Oceania",
        "standard": "AS 4068-1993",
    },
    "NA_INDUSTRIAL": {
        "display_name": "NA Industrial (42×42 in)",
        "description": "1067×1067mm — Telecom, drums, chemicals",
        "region": "North America / UK",
        "standard": "ISO 6780 size 6",
    },
}


def get_canonical_presets() -> list[str]:
    """Return canonical (non-alias) preset keys for UI display."""
    return list(PALLET_PRESET_INFO.keys())


def get_preset_label(key: str) -> str:
    """Return a UI-friendly label for a preset key.

    Format: 'Display Name (LxW mm)' for canonical presets,
    or the raw key for aliases/custom.
    """
    info = PALLET_PRESET_INFO.get(key)
    if info:
        dims = PALLET_PRESETS[key]
        return f"{info['display_name']}  —  {int(dims['length_mm'])}×{int(dims['width_mm'])}mm"
    return key


class Pallet(BaseModel):
    """Pallet dimensions and constraints."""

    length_mm: float = Field(gt=0)
    width_mm: float = Field(gt=0)
    height_mm: float = Field(gt=0, description="Pallet deck height in mm")
    max_height_mm: float = Field(gt=0, default=1800, description="Max total stack height in mm")
    max_weight_kg: float = Field(gt=0, default=1500, description="Max total weight in kg")
    pallet_type: PalletType = "CUSTOM"

    @classmethod
    def from_preset(cls, preset: str) -> "Pallet":
        """Create pallet from standard preset name.

        Accepts canonical keys (EUR_1, GMA, AU, ...) and legacy aliases
        (EUR, ISO, HALF_EUR). Case-insensitive.
        """
        key = preset.upper()
        if key not in PALLET_PRESETS:
            raise ValueError(f"Unknown preset: {preset}. Available: {list(PALLET_PRESETS.keys())}")
        return cls(**PALLET_PRESETS[key], pallet_type=key)

    def to_meters(self) -> tuple[float, float, float]:
        """Convert dimensions to meters: (length_m, width_m, height_m)."""
        return (self.length_mm / 1000, self.width_mm / 1000, self.height_mm / 1000)

    def mujoco_half_size(self) -> tuple[float, float, float]:
        """MuJoCo box half-extents in meters: (hx, hy, hz)."""
        return (self.length_mm / 2000, self.width_mm / 2000, self.height_mm / 2000)

    def usable_area_m2(self) -> float:
        """Pallet usable area in square meters."""
        return (self.length_mm / 1000) * (self.width_mm / 1000)
