# Pallet Standards Reference

Supported pallet presets in `Pallet.from_preset()`.

## Canonical Presets (9)

| Preset | Size (mm) | Standard | Region |
|--------|-----------|----------|--------|
| `EUR_1` (EPAL) | 1200×800 | UNE-EN 13698 | Europe |
| `EUR_2` | 1200×1000 | EPAL | Europe |
| `EUR_3` | 1000×1200 | EPAL | Europe |
| `EUR_6` (Half) | 800×600 | EPAL | Europe |
| `GMA` | 1219×1016 (48×40″) | GMA/ISO 6780 | North America |
| `NA_INDUSTRIAL` | 1067×1067 (42×42″) | ISO 6780 | North America / UK |
| `ASIA_1100` | 1100×1100 | JIS T11 / KS | Japan / Korea |
| `ASIA_1200` | 1200×1000 | JIS T12 / GB/T | Japan / China / ASEAN |
| `AU` | 1165×1165 | AS 4068 | Australia |

## Aliases (3)

| Alias | Resolves to | Note |
|-------|-------------|------|
| `EUR` | `EUR_1` | Backward-compatible |
| `ISO` | `ASIA_1200` | ISO 6780 size 2 |
| `HALF_EUR` | `EUR_6` | Backward-compatible |

## Usage

```python
from src.models import Pallet

pallet = Pallet.from_preset("EUR_1")
pallet = Pallet.from_preset("ASIA_1100")
```
