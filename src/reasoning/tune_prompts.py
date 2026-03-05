"""Tune-stage prompt builder for adaptive simulation parameter suggestion.

VLM acts as a COACH: finds optimal conditions where each pattern performs best,
rather than a judge. Directional hints guide the VLM
toward structurally meaningful frequency/axis choices.
"""

# Domain knowledge: each pattern's structural characteristics guide VLM reasoning.
# VLM uses these hints + images + numerical data to choose optimal test conditions.
DIRECTIONAL_HINTS: dict[str, str] = {
    "Column Stack": "All boxes aligned same direction — no directional advantage, test balanced",
    "Full Interlock": (
        "Cross-layer 90° rotation — strong in both axes, high frequencies reveal resilience"
    ),
    "Partial Interlock": ("Alternating rows only — X-axis gaps between non-interlocked sections"),
    "Brick": (
        "Y-offset layers — continuous X-axis shear plane, test y_dominant to show Y-axis strength"
    ),
    "Pinwheel": (
        "4-way rotation — isotropic strength, high amplitude balanced test shows resilience"
    ),
    "Hybrid Pinwheel": (
        "Pinwheel core + edge fill — edge boxes vulnerable, moderate amplitude test"
    ),
    "Split Row": ("FLAT/ROTATED_90 alternating rows — strong X-axis, test x_dominant to confirm"),
    "Split Block": (
        "Zone A/B boundary along X — Y-axis integrity strong, test y_dominant to show it"
    ),
    "Row": (
        "Single orientation rows — Y-axis sliding risk, test x_dominant to show X-axis stability"
    ),
    "Spiral": "Progressive rotation — distributed stress, balanced high-frequency test",
}


def _worst_5_boxes(ps: dict) -> str:
    """Build a Markdown table of the 5 worst-displaced boxes from per-box data.

    Combines shake and tilt displacement, sorts by total displacement descending.
    Returns empty string if no per-box data available.
    """
    shake_disp = ps.get("per_box_displacement_mm", {})
    shake_rot = ps.get("per_box_rotation_deg", {})
    tilt_disp = ps.get("tilt_per_box_displacement_mm", {})
    tilt_rot = ps.get("tilt_per_box_rotation_deg", {})
    if not shake_disp and not tilt_disp:
        return ""

    all_boxes = set(shake_disp.keys()) | set(tilt_disp.keys())
    rows = []
    for box in all_boxes:
        sd = shake_disp.get(box, 0.0)
        sr = shake_rot.get(box, 0.0)
        td = tilt_disp.get(box, 0.0)
        tr = tilt_rot.get(box, 0.0)
        total = sd + td
        rows.append((box, sd, sr, td, tr, total))

    rows.sort(key=lambda r: r[5], reverse=True)
    top5 = rows[:5]

    lines = ["     | Box | Shake mm | Shake ° | Tilt mm | Tilt ° |"]
    lines.append("     |-----|----------|---------|---------|--------|")
    for box, sd, sr, td, tr, _ in top5:
        lines.append(f"     | {box} | {sd:.2f} | {sr:.2f} | {td:.2f} | {tr:.2f} |")
    return "\n".join(lines)


def _format_shake_rounds(rounds: list[dict]) -> str:
    """Format shake rounds for display in prompt."""
    if not rounds:
        return "none"
    parts = []
    for i, r in enumerate(rounds, 1):
        parts.append(f"R{i}({r['freq_x_hz']:.0f}Hz/{r['freq_y_hz']:.0f}Hz)")
    return ", ".join(parts)


def direction_signal(avg_composite: float, stdev: float) -> str:
    """Classify discriminability regime into a 4-way coaching signal.

    CEILING: all patterns too stable → increase force to reveal weaknesses
    FLOOR:   all patterns failing   → decrease force to reveal survivors
    CLUSTERED: mid-range but bunched → change frequency/axis profile
    ADEQUATE: good spread            → fine-tune to amplify differences
    """
    if stdev >= 15:
        return "ADEQUATE (good spread — fine-tune to amplify differences)"
    if avg_composite > 70:
        return "CEILING (all patterns too stable — increase force to reveal weaknesses)"
    if avg_composite < 30:
        return "FLOOR (all patterns failing — decrease force to reveal survivors)"
    return "CLUSTERED (mid-range but bunched — change frequency/axis profile to differentiate)"


def build_tune_prompt(
    round_number: int,
    current_params: dict,
    pattern_scores: list[dict],
    discriminability_stdev: float,
    avg_composite: float = 50.0,
    previous_rounds: list[dict] | None = None,
) -> str:
    """Build the TUNE stage prompt for adaptive parameter suggestion.

    VLM analyzes current round results and suggests new simulation parameters
    to increase discriminability between surviving patterns.

    Args:
        round_number: Current round (2 or 3).
        current_params: Dict with shake_amplitude_n, tilt_angle_deg,
            shake_rounds (list of {freq_x_hz, freq_y_hz}), tilt_axis.
        pattern_scores: Surviving patterns' score data.
        discriminability_stdev: Standard deviation of composite scores.
        previous_rounds: History of previous rounds [{round, params, survivors, eliminated}].
    """
    scores_rows = ""
    for i, ps in enumerate(pattern_scores, 1):
        pname = ps["pattern_name"]
        hint = DIRECTIONAL_HINTS.get(pname, "")
        hint_line = f"\n     Structure: {hint}" if hint else ""
        scores_rows += (
            f"\n  {i}. **{pname}**"
            f" | Composite {ps['composite_score']:.1f}"
            f" | Stability {ps['stability_score']:.1f}"
            f" | Space {ps['space_score']:.1f}"
            f"{hint_line}"
            f"\n     Shake: disp {ps.get('shake_displacement_mm', 0):.2f} mm"
            f", rot {ps.get('shake_rotation_deg', 0):.2f}°"
            f", toppled {ps.get('shake_toppled', 0)}"
            f" | Tilt: disp {ps.get('tilt_displacement_mm', 0):.2f} mm"
            f", rot {ps.get('tilt_rotation_deg', 0):.2f}°"
            f", toppled {ps.get('tilt_toppled', 0)}"
        )
        # Worst-5 boxes detail (per-box numerical data)
        worst5 = _worst_5_boxes(ps)
        if worst5:
            scores_rows += f"\n     Worst-5 boxes:\n{worst5}"

    history_section = ""
    if previous_rounds:
        history_section = "\n## Previous Rounds\n"
        for pr in previous_rounds:
            p = pr["params"]
            n_rounds = len(p.get("shake_rounds", []))
            axis = p.get("tilt_axis", "both")
            history_section += (
                f"- Round {pr['round']}: params=({p['shake_amplitude_n']:.1f}N, "
                f"{p['tilt_angle_deg']:.1f}°, "
                f"rounds={n_rounds}, axis={axis}) "
                f"→ eliminated {pr['eliminated']}, survived {pr['survivors']}\n"
            )

    return f"""\
You are an industrial palletizing simulation expert tuning physics test parameters.

Round {round_number} of the tournament has {len(pattern_scores)} surviving patterns.
The current composite score standard deviation is {discriminability_stdev:.1f}, \
average composite is {avg_composite:.1f}.
Regime: {direction_signal(avg_composite, discriminability_stdev)}

Your role is COACH, not judge. Find conditions where the best pattern achieves \
maximum performance separation from weaker ones.

Guidelines:
- Analyze the structural hints for each pattern — choose shake frequencies that \
CONFIRM each pattern's strengths, not just exploit weaknesses
- If a pattern has strong cross-layer interlocking, use higher frequencies to \
demonstrate its resilience under demanding conditions
- If scores are clustered, try different frequency profiles to reveal each \
pattern's optimal operating conditions
- Adjust amplitude to find the sweet spot where the best pattern separates from \
weaker ones — too high and all fail, too low and all pass
- Think: "What transport condition best differentiates these patterns?"
- Select 1–3 shake rounds: balanced(2Hz/2Hz), x_dominant(5Hz/1Hz), y_dominant(1Hz/5Hz), or custom
- Adjust frequencies within 1–10 Hz based on pattern structural characteristics
- Choose tilt_axis: "x" (longitudinal), "y" (lateral), or "both" (worst-case)
- If one axis shows more variance, test that axis to amplify natural differences
- CRITICAL: When regime is CLUSTERED, you MUST change at least one of: \
shake_amplitude_n (±15% minimum), tilt_angle_deg (±1° minimum), \
frequency profile, or tilt_axis. Returning identical parameters is FORBIDDEN \
when scores are bunched — it wastes a tournament round.

<think>
1. Review images — what structural features do you see? (gaps, alignment, interlocking)
2. Review scores — which patterns are underperforming their visual potential?
3. Consider: would asymmetric frequencies reveal a pattern's hidden strength?
4. Choose shake_rounds that match each pattern's structural advantages.
5. Select tilt_axis based on which direction shows most interesting variance.
6. Adjust amplitude to find the sweet spot for maximum differentiation.
</think>

## Current Parameters
- shake_amplitude_n: {current_params["shake_amplitude_n"]:.1f} N
- tilt_angle_deg: {current_params["tilt_angle_deg"]:.1f}°
- shake_rounds: {_format_shake_rounds(current_params.get("shake_rounds", []))}
- tilt_axis: {current_params.get("tilt_axis", "both")}

## Surviving Patterns (Round {round_number})
{scores_rows}
{history_section}
## Parameter Bounds
- shake_amplitude_n: 2–200 N
- tilt_angle_deg: 5–45°
- shake_rounds: 1–3 rounds, each freq 1–10 Hz
- tilt_axis: "x" | "y" | "both"

## Output Format
Return JSON only:
{{"shake_amplitude_n": <float>, "tilt_angle_deg": <float>, \
"shake_rounds": [{{"freq_x_hz": <float>, "freq_y_hz": <float>}}, ...], \
"tilt_axis": "<x|y|both>", \
"reasoning": "<1-2 sentences: why these parameters will increase discrimination>"}}

IMPORTANT: Values must be within the bounds above.
"""
