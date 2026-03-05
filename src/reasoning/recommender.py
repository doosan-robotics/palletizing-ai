"""AI recommendation engine using Cosmos Reason2.

Orchestrates the SELECT and EXPLAIN stages of the pipeline.
"""

import logging
from typing import TYPE_CHECKING

from src.exceptions import ReasoningError

if TYPE_CHECKING:
    from src.models.state import SimParams

from src.models.box import Box
from src.models.pallet import Pallet
from src.reasoning.prompts import (
    build_explain_prompt,
    build_select_prompt,
    normalize_pattern_name,
)

logger = logging.getLogger(__name__)


class SelectResult:
    """Result of the SELECT stage."""

    def __init__(
        self,
        best_pattern: str,
        reasoning_score: float,
        reasoning: str,
        chain_of_thought: str = "",
    ):
        self.best_pattern = best_pattern
        self.reasoning_score = reasoning_score
        self.reasoning = reasoning
        self.chain_of_thought = chain_of_thought


class ExplanationResult:
    """Result of the EXPLAIN stage."""

    def __init__(
        self,
        best_pattern: str,
        explanation: str,
        key_factors: list[str],
        chain_of_thought: str = "",
    ):
        self.best_pattern = best_pattern
        self.explanation = explanation
        self.key_factors = key_factors
        self.chain_of_thought = chain_of_thought


class TuneResult:
    """Result of the TUNE stage — suggested simulation parameters."""

    def __init__(
        self,
        params: "SimParams",
        reasoning: str,
        chain_of_thought: str = "",
    ):
        self.params = params
        self.reasoning = reasoning
        self.chain_of_thought = chain_of_thought


class Recommender:
    """AI recommendation engine using Cosmos Reason2."""

    def __init__(self, client=None):
        if client is None:
            from src.reasoning.client_factory import create_cosmos_client

            self.client = create_cosmos_client()
        else:
            self.client = client

    @property
    def backend_display_name(self) -> str:
        """Human-readable description of the active VLM backend."""
        if hasattr(self.client, "backend_display_name"):
            return self.client.backend_display_name
        return "Unknown backend"

    async def select(
        self,
        box: Box,
        pattern_scores: list[dict],
        images: list[bytes] | None = None,
        pallet: Pallet | None = None,
    ) -> SelectResult:
        """SELECT stage: pick the best pattern from simulation results.

        Args:
            box: Box with physical characteristics (friction and CoG included).
            pattern_scores: List of dicts with score data per pattern.
                Expected keys: pattern_name, composite_score, stability_score, space_score,
                shake_displacement_mm, shake_rotation_deg, shake_toppled,
                tilt_displacement_mm, tilt_rotation_deg, tilt_toppled,
                total_boxes, num_layers, utilization.
            images: Optional top-view render PNGs in same order as pattern_scores.
            pallet: Pallet dimensions and constraints (uses EUR defaults if None).

        Returns:
            SelectResult with best pattern name and reasoning.
        """
        p = pallet or Pallet.from_preset("EUR")
        prompt = build_select_prompt(
            box_length_mm=box.length_mm,
            box_width_mm=box.width_mm,
            box_height_mm=box.height_mm,
            box_weight_kg=box.weight_kg,
            box_friction=box.friction,
            box_cog_offset_mm=box.cog_offset_mm,
            pallet_length_mm=p.length_mm,
            pallet_width_mm=p.width_mm,
            pallet_max_height_mm=p.max_height_mm,
            pallet_max_weight_kg=p.max_weight_kg,
            pattern_scores=pattern_scores,
        )
        thinking, parsed = await self.client.call_and_parse(prompt, images=images)
        best = parsed.get("best_pattern", "")
        best = normalize_pattern_name(best) or best
        score = float(parsed.get("reasoning_score", 50))
        reasoning = parsed.get("reasoning", "")
        return SelectResult(
            best_pattern=best,
            reasoning_score=max(0, min(100, score)),
            reasoning=reasoning,
            chain_of_thought=thinking,
        )

    async def explain(
        self,
        box: Box,
        pattern_scores: list[dict],
        best_pattern: str = "",
        pallet: Pallet | None = None,
        tournament_history: list[dict] | None = None,
    ) -> ExplanationResult | None:
        """EXPLAIN stage: explain the final recommendation rationale.

        Args:
            box: Box characteristics.
            pattern_scores: List of dicts ranked by composite score.
            best_pattern: Pattern selected in the SELECT stage.
            pallet: Pallet dimensions and constraints (uses EUR defaults if None).
            tournament_history: Optional tournament round history for context.

        Returns:
            ExplanationResult or None if explain fails.
        """
        p = pallet or Pallet.from_preset("EUR")
        # Fall back to top-ranked pattern name if best_pattern not provided
        resolved_best = best_pattern or (
            pattern_scores[0]["pattern_name"] if pattern_scores else ""
        )
        prompt = build_explain_prompt(
            box_length_mm=box.length_mm,
            box_width_mm=box.width_mm,
            box_height_mm=box.height_mm,
            box_weight_kg=box.weight_kg,
            box_friction=box.friction,
            box_cog_offset_mm=box.cog_offset_mm,
            pallet_length_mm=p.length_mm,
            pallet_width_mm=p.width_mm,
            pallet_max_height_mm=p.max_height_mm,
            pallet_max_weight_kg=p.max_weight_kg,
            best_pattern=resolved_best,
            pattern_scores=pattern_scores,
            tournament_history=tournament_history,
        )

        try:
            thinking, parsed = await self.client.call_and_parse(prompt)
        except ReasoningError as e:
            logger.warning("AI explain failed: %s", e)
            return None

        best = parsed.get("best_pattern", resolved_best)
        explanation = parsed.get("explanation", "")
        factors = parsed.get("key_factors", [])

        return ExplanationResult(
            best_pattern=best,
            explanation=explanation,
            key_factors=factors if isinstance(factors, list) else [],
            chain_of_thought=thinking,
        )

    async def tune(
        self,
        round_number: int,
        current_params: "SimParams",
        pattern_scores: list[dict],
        discriminability_stdev: float,
        avg_composite: float = 50.0,
        previous_rounds: list[dict] | None = None,
        images: list[bytes] | None = None,
    ) -> TuneResult:
        """TUNE stage: suggest new simulation parameters for next round.

        Args:
            round_number: Current tournament round (2 or 3).
            current_params: Current SimParams.
            pattern_scores: Surviving patterns' score data.
            discriminability_stdev: Stdev of composite scores.
            avg_composite: Average composite score for direction detection.
            previous_rounds: History of previous rounds.
            images: Before/after images for VLM context.

        Returns:
            TuneResult with suggested SimParams.
        """
        from src.models.state import ShakeRound, SimParams  # noqa: PLC0415
        from src.reasoning.tune_prompts import build_tune_prompt

        prompt = build_tune_prompt(
            round_number=round_number,
            current_params={
                "shake_amplitude_n": current_params.shake_amplitude_n,
                "tilt_angle_deg": current_params.tilt_angle_deg,
                "shake_rounds": [
                    {"freq_x_hz": r.freq_x_hz, "freq_y_hz": r.freq_y_hz}
                    for r in current_params.shake_rounds
                ],
                "tilt_axis": current_params.tilt_axis,
            },
            pattern_scores=pattern_scores,
            discriminability_stdev=discriminability_stdev,
            avg_composite=avg_composite,
            previous_rounds=previous_rounds,
        )
        thinking, parsed = await self.client.call_and_parse(prompt, images=images)

        # Parse shake_rounds from VLM response
        raw_rounds = parsed.get("shake_rounds")
        if isinstance(raw_rounds, list) and raw_rounds:
            shake_rounds = [
                ShakeRound(
                    freq_x_hz=float(r.get("freq_x_hz", 2.0)),
                    freq_y_hz=float(r.get("freq_y_hz", 2.0)),
                )
                for r in raw_rounds[:3]
                if isinstance(r, dict)
            ]
            if not shake_rounds:
                shake_rounds = list(current_params.shake_rounds)
        else:
            shake_rounds = list(current_params.shake_rounds)

        # Parse tilt_axis from VLM response
        raw_axis = parsed.get("tilt_axis", "")
        tilt_axis = raw_axis if raw_axis in ("x", "y", "both") else current_params.tilt_axis

        new_params = SimParams(
            shake_amplitude_n=float(
                parsed.get("shake_amplitude_n", current_params.shake_amplitude_n)
            ),
            tilt_angle_deg=float(parsed.get("tilt_angle_deg", current_params.tilt_angle_deg)),
            settle_s=current_params.settle_s,  # settle_s is not tunable — pass through
            shake_rounds=shake_rounds,
            tilt_axis=tilt_axis,
        )
        reasoning = parsed.get("reasoning", "")
        return TuneResult(
            params=new_params,
            reasoning=reasoning,
            chain_of_thought=thinking,
        )
