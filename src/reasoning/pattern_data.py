"""Static pattern metadata — names, ASCII diagrams, and domain characteristics."""

PATTERN_LIST = [
    "Column Stack",
    "Full Interlock",
    "Partial Interlock",
    "Brick",
    "Pinwheel",
    "Hybrid Pinwheel",
    "Split Row",
    "Split Block",
    "Row",
    "Spiral",
]

PATTERN_DIAGRAMS: dict[str, str] = {
    "Column Stack": """\
+---+---+---+
| → | → | → |
+---+---+---+
| → | → | → |
+---+---+---+""",
    "Full Interlock": """\
Layer 0:          Layer 1:
+---+---+---+     +--+--+--+--+
| → | → | → |     |↓ |↓ |↓ |↓ |
+---+---+---+     +--+--+--+--+
| → | → | → |     |↓ |↓ |↓ |↓ |
+---+---+---+     +--+--+--+--+""",
    "Partial Interlock": """\
Bottom layers (column):   Top layers (interlock):
+---+---+---+             +---+---+---+
| → | → | → |             | → | → | → |
+---+---+---+             +--+--+--+--+
| → | → | → |             |↓ |↓ |↓ |↓ |
+---+---+---+             +--+--+--+--+""",
    "Brick": """\
Layer 0:            Layer 1 (offset):
+---+---+---+       +--+---+---+-+
| → | → | → |         | → | → | →|
+---+---+---+       +--+---+---+-+
| → | → | → |         | → | → | →|
+---+---+---+       +--+---+---+-+""",
    "Pinwheel": """\
+---+--+--+---+
| → |↓ |↓ | → |
+---+  +  +---+
| ↑ |  |  | ↓ |
+---+--+--+---+
| ← |↑ |↑ | ← |
+---+--+--+---+""",
    "Hybrid Pinwheel": """\
+---+--+□+--+---+
| → |↓ |□|↓ | → |
+---+  +□+  +---+
| ↑ |  |□|  | ↓ |
+---+--+□+--+---+
| ← |↑ |□|↑ | ← |
+---+--+□+--+---+
□ = center filler boxes""",
    "Split Row": """\
+---+---+---+
| → | → | → |
+--+--+--+--+
|↓ |↓ |↓ |↓ |
+---+---+---+
| → | → | → |
+--+--+--+--+""",
    "Split Block": """\
+---+---+--+--+
| → | → |↓ |↓ |
+---+---+--+--+
| → | → |↓ |↓ |
+---+---+--+--+
 Zone A   Zone B""",
    "Row": """\
Layer 0 (base grid):      Layer 1 (Y-shifted):
+---+---+---+             +---+---+---+
| → | → | → |               | → | → | → |
+---+---+---+             +---+---+---+
| → | → | → |               | → | → | → |
+---+---+---+             +---+---+---+
(odd layers offset by half box width along Y)""",
    "Spiral": """\
Layer 0:        Layer 1:        Layer 2:
+---+---+---+   ·+---+---+--·  ··+---+---+·
| → | → | → |   ·| → | → | →·  ··| → | → |··
+---+---+---+   ·+---+---+--·  ··+---+---+·
| → | → | → |   ·| → | → | →·  ··| → | → |··
+---+---+---+   ·+---+---+--·  ··+---+---+·
(each layer shifted +dx,+dy; edge boxes trimmed)""",
}

PATTERN_CHARACTERISTICS: dict[str, str] = {
    "Column Stack": "All boxes aligned identically every layer — no cross-layer grip. Stable only for light loads; topples under lateral force.",
    "Full Interlock": "90° rotation every layer maximises cross-layer friction. Best choice for heavy loads and tall stacks.",
    "Partial Interlock": "Column base + interlocked upper layers. Good compromise when lower layers need high density and upper layers need stability.",
    "Brick": "Each layer offset by half box length — classic masonry bond. Reliable mid-weight pattern with good lateral resistance.",
    "Pinwheel": "4-quadrant 90° rotation creates strong corner anchoring. Ideal for tall or fragile boxes where corner support matters.",
    "Hybrid Pinwheel": "Pinwheel plus centre-fill boxes for higher density. Requires uniform surface friction; centre fill can shift if CoG is off-centre.",
    "Split Row": "Alternating FLAT/ROTATED_90 rows within each layer. High packing density with moderate cross-row grip.",
    "Split Block": "Half FLAT / half ROTATED_90 zone separation. Useful for asymmetric loads or when mixing orientations simplifies loading.",
    "Row": "Even layers use standard grid; odd layers shift half a box width along Y. The offset lets each odd-layer box bridge two even-layer boxes, improving lateral stability without rotation.",
    "Spiral": "Progressive (dx, dy) offset per layer creates a helical stack. Prevents continuous shear planes that cause cascade failure under lateral force. Edge boxes trimmed to stay within pallet bounds.",
}
