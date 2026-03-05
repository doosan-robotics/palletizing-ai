"""Tournament async pipeline runner: GENERATE -> TOURNAMENT(3 rounds) -> EXPLAIN."""

import asyncio
import json
import logging
import math
import time
from collections.abc import Callable

from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import PatternResult
from src.models.state import PatternScore, PipelineStatus, SessionState
from src.patterns.registry import PatternRegistry
from src.pipeline.state_tracker import PipelineStateTracker
from src.reasoning.prompts import build_explain_prompt
from src.reasoning.recommender import ExplanationResult, Recommender, SelectResult
from src.simulation.scene_builder import build_pattern_scene
from src.simulation.scorer import (
    run_physics_with_recording,
    run_physics_with_snapshot,
)


class PipelineRunner:
    """Tournament AI pipeline: GENERATE -> TOURNAMENT(3 rounds) -> EXPLAIN."""

    def __init__(
        self,
        state: SessionState,
        recommender: Recommender | None = None,
        on_progress: Callable[[str, str], None] | None = None,
    ):
        self.state = state
        self.recommender = recommender or Recommender()
        self.tracker = PipelineStateTracker()
        self.logger = logging.getLogger(__name__)
        self.on_progress = on_progress
        self.select_prompt: str = ""
        self.select_response: str = ""
        self.explain_prompt: str = ""
        self.explain_response: str = ""
        self.pattern_renders: dict[str, bytes] = {}

    def _progress(self, stage: str, message: str) -> None:
        if self.on_progress is not None:
            self.on_progress(stage, message)

    async def run(self) -> dict[str, PatternScore]:
        """Run tournament pipeline. Returns pattern_name -> PatternScore dict."""
        box = self.state.box
        pallet = self.state.get_pallet()
        self.tracker.start_scenario(f"pipeline_{self.state.pallet_preset}")

        try:
            timings: dict[str, float] = {}
            t0 = time.perf_counter()

            # S1: GENERATE (all 10 patterns)
            self._progress("generate", "Generating 10 patterns...")
            results = self._stage_generate(box, pallet)
            timings["generate"] = time.perf_counter() - t0

            # S2-S4: TOURNAMENT (3 rounds: 10->5->2->1)
            from src.models.state import SimParams
            from src.pipeline.tournament import TournamentPipeline

            initial_params = SimParams.from_state(self.state)
            # Use adaptive amplitude unless user explicitly changed the slider
            from src.models.state import DEFAULT_SHAKE_AMPLITUDE_N

            adaptive_amp = SimParams.adaptive_start_amplitude(box)
            user_value = initial_params.shake_amplitude_n
            if math.isclose(user_value, DEFAULT_SHAKE_AMPLITUDE_N, rel_tol=1e-6):
                effective_amp = adaptive_amp
            else:
                effective_amp = user_value  # User override wins
            initial_params = initial_params.model_copy(update={"shake_amplitude_n": effective_amp})
            tournament = TournamentPipeline(
                recommender=self.recommender,
                on_progress=self.on_progress,
            )

            t1 = time.perf_counter()
            final_scores, winner = await tournament.run(box, pallet, results, initial_params)
            timings["tournament"] = time.perf_counter() - t1

            # Store tournament results
            self.state.tournament_rounds = tournament.rounds
            self.pattern_renders = tournament.pattern_renders
            self.state.scores = final_scores
            self.state.ai_recommendation = winner

            # Merge scores from all rounds (each pattern's last known score)
            all_scores: dict[str, PatternScore] = {}
            for tr_round in tournament.rounds:
                for score in tr_round.scores:
                    all_scores[score.pattern_name] = score

            # Build tournament history for EXPLAIN prompt
            tournament_history = [
                {
                    "round": tr.round_number,
                    "params": {
                        "shake_amplitude_n": tr.params.shake_amplitude_n,
                        "tilt_angle_deg": tr.params.tilt_angle_deg,
                        "tilt_axis": tr.params.tilt_axis,
                        "shake_rounds": [
                            {"freq_x_hz": sr.freq_x_hz, "freq_y_hz": sr.freq_y_hz}
                            for sr in tr.params.shake_rounds
                        ],
                    },
                    "survivors": tr.survivors,
                    "eliminated": tr.eliminated,
                    "tune_reasoning": tr.tune_reasoning,
                }
                for tr in tournament.rounds
            ]

            # S5: EXPLAIN (final recommendation)
            self._progress("explain", "AI explaining recommendation...")
            t2 = time.perf_counter()
            select_result = SelectResult(
                best_pattern=winner,
                reasoning_score=50.0,
                reasoning="Tournament winner",
            )
            await self._stage_explain(
                box,
                all_scores,
                select_result,
                pallet,
                tournament_history=tournament_history,
            )
            timings["explain"] = time.perf_counter() - t2

            # Merge tournament sub-timings
            timings.update(tournament.timings)
            timings["total"] = time.perf_counter() - t0
            self.state.pipeline_timings = timings

            self._progress("complete", "Pipeline complete")
            self.state.status = PipelineStatus.COMPLETE
            return final_scores

        except Exception as e:
            self.state.status = PipelineStatus.ERROR
            self.state.error_message = str(e)
            self.logger.error("Pipeline failed: %s", e)
            raise

    def _stage_generate(self, box: Box, pallet: Pallet) -> dict[str, PatternResult]:
        """GENERATE: Generate coordinates for all patterns. Skips infeasible ones."""
        self.state.status = PipelineStatus.GENERATING
        self.tracker.start_stage("generate", "cosmos")
        try:
            results = {}
            for name in PatternRegistry.list_all():
                try:
                    pattern = PatternRegistry.get(name)
                    result = pattern.generate(box, pallet, max_layers=self.state.max_layers)
                    results[name] = result
                except Exception as e:
                    self.logger.warning("Pattern %s skipped: %s", name, e)
                    self._progress("generate", f"Skipped {name}: {e}")
            if not results:
                raise RuntimeError("All patterns failed to generate")
            self.state.pattern_results = results
            self.tracker.complete_stage()
            return results
        except Exception as e:
            self.tracker.fail_stage(str(e))
            raise

    def _build_pattern_scores_list(self, sorted_scores: list[PatternScore]) -> list[dict]:
        """Build the pattern_scores list dict for Cosmos prompts from sorted PatternScores."""
        return [
            {
                "pattern_name": ps.pattern_name,
                "composite_score": ps.composite_score,
                "stability_score": ps.stability_score,
                "space_score": ps.space_score,
                "shake_displacement_mm": ps.shake_result.max_displacement_mm
                if ps.shake_result
                else 0,
                "shake_rotation_deg": ps.shake_result.max_rotation_deg if ps.shake_result else 0,
                "shake_toppled": ps.shake_result.toppled_count if ps.shake_result else 0,
                "shake_topple_threshold_n": ps.shake_result.topple_threshold_n
                if ps.shake_result
                else None,
                "tilt_displacement_mm": ps.tilt_result.max_displacement_mm if ps.tilt_result else 0,
                "tilt_rotation_deg": ps.tilt_result.max_rotation_deg if ps.tilt_result else 0,
                "tilt_toppled": ps.tilt_result.toppled_count if ps.tilt_result else 0,
                "total_boxes": self.state.pattern_results[ps.pattern_name].total_boxes
                if ps.pattern_name in self.state.pattern_results
                else 0,
                "num_layers": self.state.pattern_results[ps.pattern_name].num_layers
                if ps.pattern_name in self.state.pattern_results
                else 0,
                "utilization": self.state.pattern_results[ps.pattern_name].utilization
                if ps.pattern_name in self.state.pattern_results
                else 0.0,
            }
            for ps in sorted_scores
        ]

    async def _stage_explain(
        self,
        box: Box,
        scores: dict[str, PatternScore],
        select_result: SelectResult,
        pallet: Pallet | None = None,
        tournament_history: list[dict] | None = None,
    ) -> ExplanationResult | None:
        """EXPLAIN: Cosmos explains recommendation. Failure is non-fatal."""
        self.state.status = PipelineStatus.EXPLAINING
        self.tracker.start_stage("explain", "cosmos")
        try:
            sorted_scores = sorted(scores.values(), key=lambda s: s.composite_score, reverse=True)
            for i, ps in enumerate(sorted_scores):
                ps.ai_rank = i + 1
                ps.ai_reasoning = (
                    select_result.reasoning if ps.pattern_name == select_result.best_pattern else ""
                )

            pattern_scores_list = self._build_pattern_scores_list(sorted_scores)

            explanation = await self.recommender.explain(
                box,
                pattern_scores_list,
                best_pattern=select_result.best_pattern,
                pallet=pallet,
                tournament_history=tournament_history,
            )
            p = pallet or self.state.get_pallet()
            self.explain_prompt = build_explain_prompt(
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
                best_pattern=select_result.best_pattern,
                pattern_scores=pattern_scores_list,
                tournament_history=tournament_history,
            )
            if explanation:
                self.explain_response = json.dumps(
                    {
                        "best_pattern": explanation.best_pattern,
                        "explanation": explanation.explanation,
                    },
                    indent=2,
                )
                # SELECT is authoritative — only use EXPLAIN for explanation text
                self.state.ai_explanation = explanation.explanation
            self.tracker.complete_stage()
            return explanation
        except Exception as e:
            self.tracker.fail_stage(str(e))
            self.logger.warning("Explain stage failed (non-fatal): %s", e)
            return None

    def _sim_args(self, box: Box, pallet: Pallet, name: str) -> tuple:
        from src.models.state import SimParams

        result = self.state.pattern_results[name]
        xml = build_pattern_scene(box, pallet, result)
        box_names = [f"box_{i}" for i in range(result.total_boxes)]
        params = SimParams.from_state(self.state)
        return (
            xml,
            box_names,
            self.state.settle_s,
            self.state.shake_amplitude_n,
            self.state.tilt_angle_deg,
            params.shake_rounds,
            params.tilt_axis,
        )

    async def record_best_replay(
        self,
        box: Box,
        pallet: Pallet,
        best_name: str,
        results: dict[str, PatternResult],
    ) -> tuple[bytes, bytes]:
        """Re-simulate best pattern with GIF recording. Returns (shake_gif, tilt_gif)."""
        self._progress("replay", f"Recording {best_name} replay...")
        self.state.pattern_results.setdefault(best_name, results[best_name])
        args = self._sim_args(box, pallet, best_name)
        _, _, shake_gif, tilt_gif = await asyncio.to_thread(run_physics_with_recording, *args)
        return shake_gif, tilt_gif

    async def capture_danger_snapshots(
        self,
        box: Box,
        pallet: Pallet,
        scores: dict[str, PatternScore],
        best_name: str,
        top_n: int = 4,
    ) -> dict[str, tuple[bytes, bytes]]:
        """Capture post-physics snapshots for most dangerous non-best patterns."""
        self._progress("danger", "Capturing danger analysis snapshots...")
        danger = sorted(scores.values(), key=lambda s: s.stability_score)
        danger = [s for s in danger if s.pattern_name != best_name][:top_n]
        snapshots: dict[str, tuple[bytes, bytes]] = {}
        for ps in danger:
            args = self._sim_args(box, pallet, ps.pattern_name)
            _, _, shake_png, tilt_png = await asyncio.to_thread(run_physics_with_snapshot, *args)
            snapshots[ps.pattern_name] = (shake_png, tilt_png)
        return snapshots
