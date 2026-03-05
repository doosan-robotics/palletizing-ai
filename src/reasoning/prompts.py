"""Prompt templates for Cosmos Reason2 — palletizing domain.

SELECT prompt: box friction, CoG, pallet constraints, enriched scores table
  (shake/tilt separate, num_layers, total_boxes, utilization), scoring weights.
EXPLAIN prompt: best_pattern from SELECT, structured output, ◀ SELECTED marker.
"""

from src.reasoning.pattern_data import (
    PATTERN_CHARACTERISTICS,
    PATTERN_DIAGRAMS,
    PATTERN_LIST,
)
from src.reasoning.tune_prompts import build_tune_prompt as build_tune_prompt  # re-export


def _diagrams_section(pattern_scores: list[dict]) -> str:
    """Return ASCII diagrams for patterns present in pattern_scores."""
    lines = []
    for ps in pattern_scores:
        name = ps["pattern_name"]
        diagram = PATTERN_DIAGRAMS.get(name, "")
        if diagram:
            lines.append(f"**{name}**:\n{diagram}")
    return "\n\n".join(lines)


def _characteristics_section(pattern_scores: list[dict]) -> str:
    """Return domain knowledge notes for patterns present in pattern_scores."""
    lines = []
    for ps in pattern_scores:
        name = ps["pattern_name"]
        note = PATTERN_CHARACTERISTICS.get(name, "")
        if note:
            lines.append(f"- **{name}**: {note}")
    return "\n".join(lines)


def build_select_prompt(
    box_length_mm: float,
    box_width_mm: float,
    box_height_mm: float,
    box_weight_kg: float,
    box_friction: float,
    box_cog_offset_mm: tuple[float, float, float],
    pallet_length_mm: float,
    pallet_width_mm: float,
    pallet_max_height_mm: float,
    pallet_max_weight_kg: float,
    pattern_scores: list[dict],
) -> str:
    """Build the SELECT stage prompt.

    Cosmos selects the best pattern from MuJoCo simulation results.

    Args:
        box_friction: Surface friction coefficient (0.0–1.0).
        box_cog_offset_mm: Center-of-gravity offset from geometric center (x, y, z) in mm.
        pallet_*: Pallet dimensions and constraints.
        pattern_scores: List of dicts with keys:
            pattern_name, composite_score, stability_score, space_score,
            shake_displacement_mm, shake_rotation_deg, shake_toppled,
            tilt_displacement_mm, tilt_rotation_deg, tilt_toppled,
            total_boxes, num_layers, utilization
    """
    cx, cy, cz = box_cog_offset_mm
    cog_mag = (cx**2 + cy**2 + cz**2) ** 0.5
    aspect = box_length_mm / box_height_mm if box_height_mm > 0 else 1.0
    weight_class = (
        "light (<5 kg)"
        if box_weight_kg < 5
        else "medium (5–20 kg)"
        if box_weight_kg < 20
        else "heavy (>20 kg)"
    )
    friction_desc = (
        "low (slippery)"
        if box_friction < 0.3
        else "medium"
        if box_friction < 0.7
        else "high (grippy)"
    )
    cog_note = (
        "centred — no asymmetric tipping risk"
        if cog_mag < 10
        else f"offset {cog_mag:.1f} mm — asymmetric patterns risk tipping"
    )

    scores_rows = ""
    for i, ps in enumerate(pattern_scores, 1):
        threshold = ps.get("shake_topple_threshold_n")
        threshold_str = f"{threshold:.2f} N" if threshold is not None else "survived all steps"
        scores_rows += (
            f"\n  {i:2d}. **{ps['pattern_name']}**"
            f" | Composite {ps['composite_score']:.1f}"
            f" | Stability {ps['stability_score']:.1f}"
            f" | Space {ps['space_score']:.1f}"
            f" | {ps.get('total_boxes', '?')} boxes / {ps.get('num_layers', '?')} layers"
            f" | util {ps.get('utilization', 0) * 100:.1f}%"
            f"\n      Shake: disp {ps.get('shake_displacement_mm', 0):.2f} mm"
            f", rot {ps.get('shake_rotation_deg', 0):.2f}°"
            f", toppled {ps.get('shake_toppled', 0)}"
            f", first topple at {threshold_str}"
            f" | Tilt: disp {ps.get('tilt_displacement_mm', 0):.2f} mm"
            f", rot {ps.get('tilt_rotation_deg', 0):.2f}°"
            f", toppled {ps.get('tilt_toppled', 0)}"
        )

    return f"""\
You are an industrial palletizing expert selecting the optimal stacking pattern.

Analyse MuJoCo physics simulation results and top-view render images, then select the \
single best pattern.

<think>
Reason step by step:
1. BOX PROFILE: {box_length_mm}×{box_width_mm}×{box_height_mm} mm, {box_weight_kg} kg \
({weight_class}), friction {box_friction} ({friction_desc}), CoG {cog_note}.
   Height-to-length ratio {aspect:.2f} — tall boxes (>2) favour corner-anchoring patterns \
(Pinwheel, Full Interlock).
2. STABILITY REVIEW: Shake penalty — displacement >0.5 mm: −3 pt/mm; rotation >5°: \
−2 pt/deg; topple rate × 120 (capped 100). Tilt penalty — topple-only (displacement is \
physics-normal). Weighted: 0.6×worst + 0.4×second + margin bonus up to 5 pt.
3. SPACE REVIEW: Compare total_boxes and utilization %. Height bonus: +2 pt/layer up to +10 pt.
4. SCORE WEIGHTS: Stability 40 %, Space 30 %, AI Reasoning 30 %. Choose independently \
based on physics evidence and domain knowledge — do not assume patterns are listed in any \
ranked order.
5. PATTERN FIT: Cross-reference box characteristics with pattern domain knowledge below. \
High CoG offset → avoid Hybrid Pinwheel (unstable centre fill). Low friction → prefer \
Full Interlock (maximum grip). Heavy load → avoid Column Stack.
6. IMAGE REVIEW: Render images (attached in pattern order, 1–{len(pattern_scores)}) show \
actual pallet coverage and box geometry.
</think>

## Box
- Dimensions: {box_length_mm} × {box_width_mm} × {box_height_mm} mm (L×W×H)
- Weight: {box_weight_kg} kg ({weight_class})
- Friction: {box_friction} ({friction_desc})
- CoG offset: ({cx:.1f}, {cy:.1f}, {cz:.1f}) mm — {cog_note}

## Pallet
- Surface: {pallet_length_mm} × {pallet_width_mm} mm
- Max stack height: {pallet_max_height_mm} mm | Max total weight: {pallet_max_weight_kg} kg

## Simulation Results
{scores_rows}

## Pattern Domain Knowledge
{_characteristics_section(pattern_scores)}

## Top-View Diagrams (→ = FLAT, ↓ = ROTATED_90)
{_diagrams_section(pattern_scores)}

## Render Images
Images 1–{len(pattern_scores)} correspond to the patterns listed above in order.

## Output Format
Return JSON only:
{{"best_pattern": "<exact name from list above>", "reasoning_score": 85, \
"reasoning": "<2–3 sentences: why this pattern fits this specific box/pallet combination>"}}

IMPORTANT: best_pattern must be one of the pattern names listed above. \
reasoning_score is your confidence 0–100.
"""


def _tournament_section(tournament_history: list[dict]) -> str:
    """Build a tournament history section for the EXPLAIN prompt."""
    lines: list[str] = []
    for rh in tournament_history:
        p = rh["params"]
        n_rounds = len(p.get("shake_rounds", []))
        axis = p.get("tilt_axis", "both")
        line = (
            f"- **Round {rh['round']}**: "
            f"params=({p['shake_amplitude_n']:.0f}N, "
            f"{p['tilt_angle_deg']:.0f}\u00b0, "
            f"rounds={n_rounds}, axis={axis}) \u2192 "
            f"eliminated {rh['eliminated']}, "
            f"survived {rh['survivors']}"
        )
        if rh.get("tune_reasoning"):
            line += f"\n  Tune reasoning: {rh['tune_reasoning']}"
        lines.append(line)
    return "\n".join(lines)


def build_explain_prompt(
    box_length_mm: float,
    box_width_mm: float,
    box_height_mm: float,
    box_weight_kg: float,
    box_friction: float,
    box_cog_offset_mm: tuple[float, float, float],
    pallet_length_mm: float,
    pallet_width_mm: float,
    pallet_max_height_mm: float,
    pallet_max_weight_kg: float,
    best_pattern: str,
    pattern_scores: list[dict],
    tournament_history: list[dict] | None = None,
) -> str:
    """Build the EXPLAIN stage prompt.

    Cosmos explains the final recommendation rationale.

    Args:
        best_pattern: Pattern name selected in the SELECT stage.
        pattern_scores: List of dicts ranked by composite score.
        tournament_history: Optional list of round dicts with keys:
            round, params, survivors, eliminated, tune_reasoning.
    """
    cx, cy, cz = box_cog_offset_mm
    best_rank = next(
        (i + 1 for i, ps in enumerate(pattern_scores) if ps["pattern_name"] == best_pattern),
        "?",
    )

    scores_rows = ""
    for i, ps in enumerate(pattern_scores, 1):
        marker = " ◀ SELECTED" if ps["pattern_name"] == best_pattern else ""
        scores_rows += (
            f"\n  {i:2d}. **{ps['pattern_name']}**{marker}"
            f" | Composite {ps['composite_score']:.1f}"
            f" | Stability {ps['stability_score']:.1f}"
            f" | Space {ps['space_score']:.1f}"
        )

    if tournament_history:
        tournament_block = (
            "## Tournament History\n" + _tournament_section(tournament_history) + "\n\n"
        )
    else:
        tournament_block = ""

    return f"""\
You are an industrial palletizing expert explaining a recommendation to a logistics engineer.

The AI selected **{best_pattern}** (rank {best_rank}/{len(pattern_scores)}) as the optimal \
stacking pattern. Explain why this is the best choice for this specific box and pallet.

<think>
Structure your analysis:
1. What physical characteristics of this box make {best_pattern} the right fit?
2. What does the simulation evidence (shake/tilt results) say about {best_pattern} vs alternatives?
3. What are the practical implications — transport stability, space efficiency, loading ease?
4. What are the key trade-offs vs the 2nd- and 3rd-ranked patterns?
5. Based on the simulation parameters where {best_pattern} performed best, what real-world \
transport conditions match? Reference: air-ride truck ~1-2Hz low amplitude, \
leaf-spring truck 3-5Hz moderate amplitude, forklift/rough terrain 5-8Hz high amplitude.
</think>

## Box
- Dimensions: {box_length_mm} × {box_width_mm} × {box_height_mm} mm | \
Weight: {box_weight_kg} kg
- Friction: {box_friction} | CoG offset: ({cx:.1f}, {cy:.1f}, {cz:.1f}) mm

## Pallet: {pallet_length_mm} × {pallet_width_mm} mm | \
Max height: {pallet_max_height_mm} mm | Max weight: {pallet_max_weight_kg} kg

## Simulation Results (ranked by composite score)
{scores_rows}

{tournament_block}\
## Output Format
Return JSON only:
{{
  "best_pattern": "{best_pattern}",
  "explanation": "<3 paragraphs: 1) why this pattern suits this box/pallet physically, \
2) simulation evidence supporting the choice, \
3) practical recommendation and key trade-offs vs alternatives>",
  "key_factors": ["<physical/geometric factor>", "<stability factor>", \
"<space/efficiency factor>"],
  "transport_recommendation": "<1 sentence: recommended transport mode based on simulation \
conditions where this pattern excelled, e.g. 'Suitable for leaf-spring truck transport (3-5Hz)'>"
}}
"""


def normalize_pattern_name(name: str) -> str | None:
    """Match a potentially fuzzy pattern name to an exact one from PATTERN_LIST.

    Returns None if no match found.
    """
    if not name:
        return None

    # Exact match
    if name in PATTERN_LIST:
        return name

    # Case-insensitive match
    lower_map = {p.lower(): p for p in PATTERN_LIST}
    if name.lower() in lower_map:
        return lower_map[name.lower()]

    # Partial match (contains)
    name_lower = name.lower()
    for pattern in PATTERN_LIST:
        if name_lower in pattern.lower() or pattern.lower() in name_lower:
            return pattern

    return None
