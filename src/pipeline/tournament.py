"""3-round adaptive tournament pipeline for pattern elimination.

R1: 10 -> simulate(user params) -> cut bottom 5 -> 5 remain
R2: VLM tunes params -> simulate(new params) -> cut bottom 3 -> 2 remain
R3: VLM tunes params -> simulate(new params) -> final 1 selected

Cuts ALWAYS by deterministic composite_score. VLM only suggests params.
Each round's scores are independent. Parsing failure: 1 retry then fallback.
"""

import asyncio
import logging
import statistics
import time
from collections.abc import Callable

from src.evaluation.scoring import compute_composite_score, compute_space_score
from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import PatternResult
from src.models.state import PatternScore, ShakeRound, SimParams, TournamentRound
from src.simulation.camera import render_pattern_isoview
from src.simulation.scene_builder import build_pattern_scene
from src.simulation.scorer import (
    compute_stability_score,
    run_physics,
)

logger = logging.getLogger(__name__)

ROUNDS: list[tuple[int, int]] = [(1, 5), (2, 2), (3, 1)]
SHAKE_MIN, SHAKE_MAX = 2.0, 200.0
TILT_MIN, TILT_MAX = 5.0, 45.0
SETTLE_MIN, SETTLE_MAX = 0.5, 5.0


FREQ_MIN, FREQ_MAX = 1.0, 10.0
MAX_ENERGY_FACTOR = 600.0  # amplitude_n * max(freq) upper bound

# Staleness detection: VLM returned same params under CLUSTERED regime
STALE_DISC_THRESHOLD = 5.0  # stdev below this = scores are bunched
STALE_SHAKE_DELTA = 0.5  # N — below this = shake unchanged
STALE_TILT_DELTA = 0.1  # degrees — below this = tilt unchanged


def _cap_energy(p: SimParams) -> SimParams:
    """Cap total shake energy to prevent unrealistic amplitude × frequency combos.

    If amplitude_n * max(freq_x, freq_y) exceeds MAX_ENERGY_FACTOR for any round,
    scale down that round's frequencies proportionally.
    """
    capped_rounds = []
    for r in p.shake_rounds:
        max_freq = max(r.freq_x_hz, r.freq_y_hz)
        energy = p.shake_amplitude_n * max_freq
        if energy > MAX_ENERGY_FACTOR:
            scale = MAX_ENERGY_FACTOR / energy
            capped_rounds.append(
                ShakeRound(
                    freq_x_hz=max(FREQ_MIN, r.freq_x_hz * scale),
                    freq_y_hz=max(FREQ_MIN, r.freq_y_hz * scale),
                )
            )
        else:
            capped_rounds.append(r)
    return p.model_copy(update={"shake_rounds": capped_rounds})


def _clamp_params(p: SimParams) -> SimParams:
    """Clamp VLM-suggested params to valid bounds."""
    clamped_rounds = [
        ShakeRound(
            freq_x_hz=max(1.0, min(10.0, r.freq_x_hz)),
            freq_y_hz=max(1.0, min(10.0, r.freq_y_hz)),
        )
        for r in p.shake_rounds[:3]
    ]
    tilt_axis = p.tilt_axis if p.tilt_axis in ("x", "y", "both") else "both"
    return SimParams(
        shake_amplitude_n=max(SHAKE_MIN, min(SHAKE_MAX, p.shake_amplitude_n)),
        tilt_angle_deg=max(TILT_MIN, min(TILT_MAX, p.tilt_angle_deg)),
        settle_s=max(SETTLE_MIN, min(SETTLE_MAX, p.settle_s)),
        shake_rounds=clamped_rounds,
        tilt_axis=tilt_axis,
    )


def _cap_change(new: SimParams, prev: SimParams) -> SimParams:
    """Cap per-round change for gradual difficulty scaling (bidirectional).

    Limits: shake 0.75x–1.25x, tilt ±2° per round.
    shake_rounds/tilt_axis are direction choices, not intensity — pass through.
    Must exceed auto_adjust() range so VLM success produces
    measurably different outcomes than fallback.
    """
    clamped_shake = max(
        prev.shake_amplitude_n * 0.75,
        min(new.shake_amplitude_n, prev.shake_amplitude_n * 1.25),
    )
    clamped_tilt = max(
        prev.tilt_angle_deg - 2.0,
        min(new.tilt_angle_deg, prev.tilt_angle_deg + 2.0),
    )
    return SimParams(
        shake_amplitude_n=clamped_shake,
        tilt_angle_deg=clamped_tilt,
        settle_s=new.settle_s,
        shake_rounds=new.shake_rounds,  # pass through
        tilt_axis=new.tilt_axis,  # pass through
    )


def _sr(r, attr):
    """Safe read: get StabilityResult attribute or 0."""
    return getattr(r, attr, 0) if r else 0


def _score_dict(ps: PatternScore, results: dict[str, PatternResult]) -> dict:
    """Convert a PatternScore to a prompt-ready dict with per-box data."""
    pr = results.get(ps.pattern_name)
    d = {
        "pattern_name": ps.pattern_name,
        "composite_score": ps.composite_score,
        "stability_score": ps.stability_score,
        "space_score": ps.space_score,
        "shake_displacement_mm": _sr(ps.shake_result, "max_displacement_mm"),
        "shake_rotation_deg": _sr(ps.shake_result, "max_rotation_deg"),
        "shake_toppled": _sr(ps.shake_result, "toppled_count"),
        "tilt_displacement_mm": _sr(ps.tilt_result, "max_displacement_mm"),
        "tilt_rotation_deg": _sr(ps.tilt_result, "max_rotation_deg"),
        "tilt_toppled": _sr(ps.tilt_result, "toppled_count"),
        "total_boxes": pr.total_boxes if pr else 0,
        "num_layers": pr.num_layers if pr else 0,
        "utilization": pr.utilization if pr else 0.0,
    }
    # Per-box data for TUNE numerical analysis
    if ps.shake_result and ps.shake_result.per_box_displacement_mm:
        d["per_box_displacement_mm"] = ps.shake_result.per_box_displacement_mm
        d["per_box_rotation_deg"] = ps.shake_result.per_box_rotation_deg
    if ps.tilt_result and ps.tilt_result.per_box_displacement_mm:
        d["tilt_per_box_displacement_mm"] = ps.tilt_result.per_box_displacement_mm
        d["tilt_per_box_rotation_deg"] = ps.tilt_result.per_box_rotation_deg
    return d


class TournamentPipeline:
    """3-round elimination tournament with adaptive parameter tuning."""

    def __init__(
        self,
        recommender,  # Recommender (avoids circular import)
        on_progress: Callable[[str, str], None] | None = None,
    ):
        self.recommender = recommender
        self.on_progress = on_progress
        self.rounds: list[TournamentRound] = []
        self.pattern_renders: dict[str, bytes] = {}
        self.timings: dict[str, float] = {}

    def _progress(self, stage: str, msg: str) -> None:
        if self.on_progress:
            self.on_progress(stage, msg)

    async def run(
        self,
        box: Box,
        pallet: Pallet,
        results: dict[str, PatternResult],
        initial_params: SimParams,
    ) -> tuple[dict[str, PatternScore], str]:
        """Run 3-round tournament. Returns (final_scores, winner_name)."""
        params = initial_params
        alive = list(results.keys())

        for rnd_num, keep in ROUNDS:
            t0 = time.perf_counter()
            self._progress(f"round{rnd_num}", f"Round {rnd_num}: {len(alive)} patterns...")

            if rnd_num > 1:
                params = await self._tune_params(
                    rnd_num,
                    params,
                    alive,
                    results,
                    box,
                    pallet,
                )

            scores, renders = await self._simulate_round(
                box,
                pallet,
                results,
                alive,
                params,
            )
            self.pattern_renders.update(renders)

            ranked = sorted(scores.values(), key=lambda s: s.composite_score, reverse=True)
            survivors = [s.pattern_name for s in ranked[:keep]]
            eliminated = [s.pattern_name for s in ranked[keep:]]

            rnd = TournamentRound(
                round_number=rnd_num,
                params=params,
                scores=list(scores.values()),
                survivors=survivors,
                eliminated=eliminated,
            )
            self.rounds.append(rnd)
            self.timings[f"round{rnd_num}"] = time.perf_counter() - t0
            logger.info("Round %d: survivors=%s, eliminated=%s", rnd_num, survivors, eliminated)
            self._progress(f"round{rnd_num}", f"Round {rnd_num} done: {survivors} survive")
            alive = survivors

        winner = alive[0]
        final_scores = {s.pattern_name: s for s in self.rounds[-1].scores}
        return final_scores, winner

    async def _simulate_round(
        self,
        box: Box,
        pallet: Pallet,
        results: dict[str, PatternResult],
        names: list[str],
        params: SimParams,
    ) -> tuple[dict[str, PatternScore], dict[str, bytes]]:
        """Run physics for given patterns in parallel. Returns scores and renders.

        MuJoCo C extension releases GIL, so asyncio.gather with to_thread
        achieves true parallelism for 5-8x speedup on multi-core CPUs.
        """
        self._progress("simulate", f"Simulating {len(names)} patterns in parallel...")

        async def _sim_one(name: str) -> tuple[str, PatternScore, bytes]:
            pr = results[name]
            xml = build_pattern_scene(box, pallet, pr)
            bnames = [f"box_{i}" for i in range(pr.total_boxes)]
            render, (shake, tilt) = await asyncio.gather(
                asyncio.to_thread(render_pattern_isoview, xml),
                asyncio.to_thread(
                    run_physics,
                    xml,
                    bnames,
                    params.settle_s,
                    params.shake_amplitude_n,
                    params.tilt_angle_deg,
                    params.shake_rounds,
                    params.tilt_axis,
                ),
            )
            stab = compute_stability_score(shake, tilt, params.shake_amplitude_n)
            space = compute_space_score(pr.utilization, pr.num_layers)
            score = PatternScore(
                pattern_name=name,
                stability_score=stab,
                space_score=space,
                composite_score=compute_composite_score(stab, space),
                shake_result=shake,
                tilt_result=tilt,
            )
            return name, score, render

        sim_results = await asyncio.gather(*[_sim_one(n) for n in names])
        scores: dict[str, PatternScore] = {}
        renders: dict[str, bytes] = {}
        for name, score, render in sim_results:
            scores[name] = score
            renders[name] = render
        return scores, renders

    async def _tune_params(
        self,
        round_number: int,
        current: SimParams,
        alive: list[str],
        results: dict[str, PatternResult],
        box: Box,
        pallet: Pallet,
    ) -> SimParams:
        """Ask VLM for new params. 1 retry, then auto_adjust fallback."""
        self._progress("tune", f"VLM tuning params for round {round_number}...")
        last = self.rounds[-1] if self.rounds else None
        sdicts = self._survivor_dicts(last, results) if last else []
        images = await self._capture_tune_images(box, pallet, results, alive, current)
        disc = self._discriminability(sdicts)
        avg = self._avg_composite(sdicts)
        prev = self._prev_history()

        for attempt in range(2):
            try:
                tr = await self.recommender.tune(
                    round_number=round_number,
                    current_params=current,
                    pattern_scores=sdicts,
                    discriminability_stdev=disc,
                    avg_composite=avg,
                    previous_rounds=prev,
                    images=images,
                )
                new = _cap_energy(_cap_change(_clamp_params(tr.params), current))
                # Staleness detection: if VLM returned same params under CLUSTERED
                if (
                    disc < STALE_DISC_THRESHOLD
                    and abs(new.shake_amplitude_n - current.shake_amplitude_n) < STALE_SHAKE_DELTA
                    and abs(new.tilt_angle_deg - current.tilt_angle_deg) < STALE_TILT_DELTA
                ):
                    logger.warning(
                        "VLM returned stale params (disc=%.1f) — forcing auto_adjust",
                        disc,
                    )
                    new = _cap_energy(_cap_change(_clamp_params(current.auto_adjust(avg)), current))
                    # Rotate frequency profile to force differentiation
                    rotated = new.shake_rounds[1:] + new.shake_rounds[:1]
                    new = new.model_copy(update={"shake_rounds": rotated})  # pragma: no cover
                if self.rounds:
                    self.rounds[-1].tune_reasoning = tr.reasoning
                self._progress(
                    "tune",
                    f"New params: {new.shake_amplitude_n:.0f}N, {new.tilt_angle_deg:.0f}deg",
                )
                return new
            except Exception as exc:
                if attempt == 0:
                    logger.warning("VLM tune attempt 1 failed: %s", exc)
                    self._progress("tune", f"Tune retry ({exc})...")
                else:
                    logger.warning("VLM tune failed twice: %s", exc)

        fb = _cap_energy(_cap_change(_clamp_params(current.auto_adjust(avg)), current))
        self._progress("tune", f"Fallback: {fb.shake_amplitude_n:.0f}N, {fb.tilt_angle_deg:.0f}deg")
        return fb

    async def _capture_tune_images(
        self,
        box: Box,
        pallet: Pallet,
        results: dict[str, PatternResult],
        names: list[str],
        params: SimParams,
    ) -> list[bytes]:
        """Capture 1 Before image per pattern (no post-sim renders).

        Post-Shake/Post-Tilt renders removed: at GSD 5.18mm/px, sub-pixel
        displacements (2mm = 0.39px) are invisible. Numerical data in prompt
        provides far better signal. Saves 10-21 simulations per TUNE call.
        """
        imgs: list[bytes] = []
        for name in names:
            pr = results[name]
            xml = build_pattern_scene(box, pallet, pr)
            imgs.append(await asyncio.to_thread(render_pattern_isoview, xml))
        return imgs

    def _avg_composite(self, sdicts: list[dict]) -> float:
        """Average composite score of survivors for direction detection."""
        if not sdicts:
            return 50.0
        return statistics.mean(d["composite_score"] for d in sdicts)

    def _discriminability(self, sdicts: list[dict]) -> float:
        """Stdev of composite scores as discriminability metric."""
        if len(sdicts) < 2:
            return 0.0
        return statistics.stdev(d["composite_score"] for d in sdicts)

    def _prev_history(self) -> list[dict]:
        """Build previous-rounds history for VLM context."""
        return [
            {
                "round": r.round_number,
                "params": {
                    "shake_amplitude_n": r.params.shake_amplitude_n,
                    "tilt_angle_deg": r.params.tilt_angle_deg,
                    "shake_rounds": [
                        {"freq_x_hz": sr.freq_x_hz, "freq_y_hz": sr.freq_y_hz}
                        for sr in r.params.shake_rounds
                    ],
                    "tilt_axis": r.params.tilt_axis,
                },
                "survivors": r.survivors,
                "eliminated": r.eliminated,
            }
            for r in self.rounds
        ]

    def _survivor_dicts(
        self,
        rnd: TournamentRound,
        results: dict[str, PatternResult],
    ) -> list[dict]:
        """Convert survivor PatternScores to prompt-ready dicts."""
        return [_score_dict(s, results) for s in rnd.scores if s.pattern_name in rnd.survivors]
