"""Comprehensive scoring system for palletizing pattern evaluation.

Provides Stability(0-100), Space(0-100), and Composite scores
with detailed breakdown for pattern comparison.

Phase 14a: 5-expert consensus calibration — weighted combination,
lower thresholds, margin bonus, mean displacement penalty.
"""

from dataclasses import dataclass

from src.models.stability import StabilityResult
from src.models.state import DEFAULT_SHAKE_AMPLITUDE_N


@dataclass
class ScoreBreakdown:
    """Detailed score breakdown for a single pattern."""

    pattern_name: str
    stability_score: float  # 0-100
    space_score: float  # 0-100
    composite_score: float  # 0-100

    # Stability sub-components
    shake_penalty: float = 0.0
    tilt_penalty: float = 0.0
    total_toppled: int = 0
    max_displacement_mm: float = 0.0
    max_rotation_deg: float = 0.0

    # Margin bonus (shake topple threshold safety factor)
    margin_bonus: float = 0.0

    # Reasoning (from AI, None = no AI score yet)
    reasoning_score: float | None = None

    # Space sub-components
    utilization: float = 0.0  # 0-1
    total_boxes: int = 0
    num_layers: int = 0


STABILITY_WEIGHT_WITH_AI = 0.4
SPACE_WEIGHT_WITH_AI = 0.3
REASONING_WEIGHT = 0.3
STABILITY_WEIGHT_NO_AI = 0.5
SPACE_WEIGHT_NO_AI = 0.5

# Stability penalty constants
# Topple penalty: rate-based (toppled/total * 120), capped at 100.
# 3-expert consensus: 25% topple → 30pt, 50% → 60pt, 83%+ → 0 score.
TOPPLE_RATE_MULTIPLIER = 120.0
TOPPLE_RATE_CAP = 100.0
# Phase 14a C2: lowered from 2.0/1.0 for sub-mm sensitivity (sturdy-box differentiation).
DISPLACEMENT_THRESHOLD_MM = 0.5
DISPLACEMENT_PENALTY_PER_MM = 3.0
ROTATION_THRESHOLD_DEG = 5.0
ROTATION_PENALTY_PER_DEG = 2.0
# Phase 14a M2: mean displacement penalty for whole-stack cohesion.
MEAN_DISPLACEMENT_THRESHOLD_MM = 0.3
MEAN_DISPLACEMENT_PENALTY_PER_MM = 1.5
# Phase 14a C3: margin bonus for topple threshold safety factor.
MARGIN_BONUS_MAX = 5.0
# Phase 14a C1: weighted combination constants.
WORST_WEIGHT = 0.6
SECOND_WEIGHT = 0.4

HEIGHT_BONUS_PER_LAYER = 2.0
MAX_HEIGHT_BONUS = 10.0


def compute_test_penalty(result: StabilityResult) -> float:
    """Compute penalty from a single stability test result.

    Includes rate-based topple, max displacement, rotation, and mean displacement.
    """
    penalty = 0.0
    if result.total_boxes > 0:
        topple_rate = result.toppled_count / result.total_boxes
        penalty += min(TOPPLE_RATE_CAP, topple_rate * TOPPLE_RATE_MULTIPLIER)
    if result.max_displacement_mm > DISPLACEMENT_THRESHOLD_MM:
        penalty += (
            result.max_displacement_mm - DISPLACEMENT_THRESHOLD_MM
        ) * DISPLACEMENT_PENALTY_PER_MM
    if result.max_rotation_deg > ROTATION_THRESHOLD_DEG:
        penalty += (result.max_rotation_deg - ROTATION_THRESHOLD_DEG) * ROTATION_PENALTY_PER_DEG
    mean_excess = max(0.0, result.mean_displacement_mm - MEAN_DISPLACEMENT_THRESHOLD_MM)
    penalty += mean_excess * MEAN_DISPLACEMENT_PENALTY_PER_MM
    return penalty


def compute_tilt_penalty(result: StabilityResult) -> float:
    """Compute tilt-specific penalty: topple-only per EUMOS/ISTA/ASTM standards.

    Industry tilt tests (EUMOS 40509, ISTA 3B, ASTM D6055) assess topple/collapse,
    not mm displacement. Gravity-induced sliding at 15° is physics-normal and
    penalizing it collapses score differentiation.
    """
    penalty = 0.0
    if result.total_boxes > 0:
        topple_rate = result.toppled_count / result.total_boxes
        penalty += min(TOPPLE_RATE_CAP, topple_rate * TOPPLE_RATE_MULTIPLIER)
    return penalty


def _weighted_penalty(shake_penalty: float, tilt_penalty: float) -> float:
    """Combine shake/tilt penalties: 0.6*worst + 0.4*second (Phase 14a C1).

    Note: tilt_penalty should come from compute_tilt_penalty() (topple-only),
    not compute_test_penalty() which includes displacement/rotation.
    """
    worst = max(shake_penalty, tilt_penalty)
    second = min(shake_penalty, tilt_penalty)
    return WORST_WEIGHT * worst + SECOND_WEIGHT * second


def compute_margin_bonus(result: StabilityResult, max_amplitude: float = 5.0) -> float:
    """Bonus 0-5 for patterns surviving longer before first topple (shake only).

    Patterns that survived all amplitude steps get max bonus.
    Per A2: only applies to shake results (tilt has no topple_threshold_n).
    """
    if max_amplitude <= 0:
        return 0.0
    if result.topple_threshold_n is None:
        return MARGIN_BONUS_MAX  # survived all steps
    ratio = result.topple_threshold_n / max_amplitude
    return min(MARGIN_BONUS_MAX, ratio * MARGIN_BONUS_MAX)


def compute_penalty_detail(
    shake: StabilityResult,
    tilt: StabilityResult,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
) -> dict:
    """Compute detailed penalty breakdown for transparency UI.

    Returns dict with per-test penalties, weighted total, and margin bonus.
    """
    details = {}
    for test_name, result in [("shake", shake), ("tilt", tilt)]:
        topple_rate = result.toppled_count / result.total_boxes if result.total_boxes > 0 else 0.0
        topple_penalty = min(TOPPLE_RATE_CAP, topple_rate * TOPPLE_RATE_MULTIPLIER)
        # Tilt: topple-only per EUMOS/ISTA/ASTM (displacement is physics-normal at 15°)
        if test_name == "tilt":
            details[test_name] = {
                "toppled_count": result.toppled_count,
                "topple_penalty": topple_penalty,
                "displacement_mm": result.max_displacement_mm,
                "displacement_excess_mm": 0.0,
                "displacement_penalty": 0.0,
                "mean_displacement_mm": result.mean_displacement_mm,
                "mean_displacement_penalty": 0.0,
                "rotation_deg": result.max_rotation_deg,
                "rotation_excess_deg": 0.0,
                "rotation_penalty": 0.0,
                "total_penalty": topple_penalty,
            }
        else:
            disp_excess = max(0.0, result.max_displacement_mm - DISPLACEMENT_THRESHOLD_MM)
            disp_penalty = disp_excess * DISPLACEMENT_PENALTY_PER_MM
            rot_excess = max(0.0, result.max_rotation_deg - ROTATION_THRESHOLD_DEG)
            rot_penalty = rot_excess * ROTATION_PENALTY_PER_DEG
            mean_excess = max(0.0, result.mean_displacement_mm - MEAN_DISPLACEMENT_THRESHOLD_MM)
            mean_penalty = mean_excess * MEAN_DISPLACEMENT_PENALTY_PER_MM
            details[test_name] = {
                "toppled_count": result.toppled_count,
                "topple_penalty": topple_penalty,
                "displacement_mm": result.max_displacement_mm,
                "displacement_excess_mm": disp_excess,
                "displacement_penalty": disp_penalty,
                "mean_displacement_mm": result.mean_displacement_mm,
                "mean_displacement_penalty": mean_penalty,
                "rotation_deg": result.max_rotation_deg,
                "rotation_excess_deg": rot_excess,
                "rotation_penalty": rot_penalty,
                "total_penalty": topple_penalty + disp_penalty + rot_penalty + mean_penalty,
            }
    weighted = _weighted_penalty(
        details["shake"]["total_penalty"], details["tilt"]["total_penalty"]
    )
    bonus = compute_margin_bonus(shake, shake_amplitude_n)
    details["total_penalty"] = weighted
    details["margin_bonus"] = bonus
    details["stability_score"] = max(0.0, min(100.0, 100.0 - weighted + bonus))
    return details


def compute_stability_score(
    shake: StabilityResult,
    tilt: StabilityResult,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
) -> float:
    """Compute 0-100 stability score from 2 test results.

    Phase 14a: weighted combination (0.6*worst + 0.4*second) + margin bonus.
    """
    penalty = _weighted_penalty(compute_test_penalty(shake), compute_tilt_penalty(tilt))
    bonus = compute_margin_bonus(shake, shake_amplitude_n)
    return max(0.0, min(100.0, 100.0 - penalty + bonus))


def compute_space_score(utilization: float, num_layers: int) -> float:
    """Compute 0-100 space score from utilization and layer count.

    Formula: min(100, utilization*100 + height_bonus).
    Height bonus: 2 points per layer, capped at 10.
    """
    height_bonus = min(MAX_HEIGHT_BONUS, num_layers * HEIGHT_BONUS_PER_LAYER)
    return min(100.0, utilization * 100.0 + height_bonus)


def compute_composite_score(
    stability: float,
    space: float,
    reasoning: float | None = None,
) -> float:
    """Compute weighted composite score.

    With AI reasoning: 0.4*stability + 0.3*space + 0.3*reasoning.
    Without AI: 0.5*stability + 0.5*space.
    """
    if reasoning is not None:
        return (
            STABILITY_WEIGHT_WITH_AI * stability
            + SPACE_WEIGHT_WITH_AI * space
            + REASONING_WEIGHT * reasoning
        )
    return STABILITY_WEIGHT_NO_AI * stability + SPACE_WEIGHT_NO_AI * space


def score_pattern(
    pattern_name: str,
    shake: StabilityResult,
    tilt: StabilityResult,
    utilization: float,
    total_boxes: int,
    num_layers: int,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
) -> ScoreBreakdown:
    """Score a single pattern with full breakdown."""
    shake_penalty = compute_test_penalty(shake)
    tilt_penalty = compute_tilt_penalty(tilt)

    weighted_penalty = _weighted_penalty(shake_penalty, tilt_penalty)
    bonus = compute_margin_bonus(shake, shake_amplitude_n)
    stability = max(0.0, min(100.0, 100.0 - weighted_penalty + bonus))
    space = compute_space_score(utilization, num_layers)
    composite = compute_composite_score(stability, space)

    total_toppled = shake.toppled_count + tilt.toppled_count
    max_disp = max(shake.max_displacement_mm, tilt.max_displacement_mm)
    max_rot = max(shake.max_rotation_deg, tilt.max_rotation_deg)

    return ScoreBreakdown(
        pattern_name=pattern_name,
        stability_score=stability,
        space_score=space,
        composite_score=composite,
        shake_penalty=shake_penalty,
        tilt_penalty=tilt_penalty,
        total_toppled=total_toppled,
        max_displacement_mm=max_disp,
        max_rotation_deg=max_rot,
        margin_bonus=bonus,
        reasoning_score=None,
        utilization=utilization,
        total_boxes=total_boxes,
        num_layers=num_layers,
    )


def rank_patterns(scores: list[ScoreBreakdown]) -> list[ScoreBreakdown]:
    """Sort patterns by composite score descending."""
    return sorted(scores, key=lambda s: s.composite_score, reverse=True)
