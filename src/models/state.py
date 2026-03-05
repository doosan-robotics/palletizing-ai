"""Session state models for the NiceGUI dashboard."""

import math
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import PatternResult
from src.models.stability import StabilityResult


# Canonical defaults — import these instead of hardcoding magic numbers
DEFAULT_SHAKE_AMPLITUDE_N = 5.0
DEFAULT_TILT_ANGLE_DEG = 15.0
DEFAULT_SETTLE_S = 2.0


def effective_shake_amplitude(user_value: float, box: "Box", target_g: float = 0.1) -> float:
    """Return adaptive amplitude if user hasn't changed from default, else user value."""
    if math.isclose(user_value, DEFAULT_SHAKE_AMPLITUDE_N, rel_tol=1e-6):
        force = box.weight_kg * 9.81 * target_g
        return max(2.0, min(100.0, round(force, 1)))
    return user_value


class PipelineStatus(str, Enum):
    """Current status of the simulation pipeline."""

    IDLE = "idle"
    GENERATING = "generating"
    SIMULATING = "simulating"
    SELECTING = "selecting"
    EXPLAINING = "explaining"
    COMPLETE = "complete"
    ERROR = "error"


class ShakeRound(BaseModel):
    """A single shake test round with frequency pair."""

    freq_x_hz: float = Field(default=2.0, ge=1.0, le=10.0)
    freq_y_hz: float = Field(default=2.0, ge=1.0, le=10.0)


class PatternScore(BaseModel):
    """Composite score for a single pattern."""

    pattern_name: str
    stability_score: float = Field(ge=0, le=100, default=0.0)
    space_score: float = Field(ge=0, le=100, default=0.0)
    composite_score: float = Field(ge=0, le=100, default=0.0)
    reasoning_score: float | None = Field(ge=0, le=100, default=None)
    shake_result: StabilityResult | None = None
    tilt_result: StabilityResult | None = None

    # AI recommendation fields
    ai_composite_score: float | None = None  # 3-factor AI-adjusted score (separate from physics)
    ai_rank: int | None = None
    ai_reasoning: str = ""


class SimParams(BaseModel):
    """Simulation parameters for a tournament round."""

    shake_amplitude_n: float = Field(default=DEFAULT_SHAKE_AMPLITUDE_N, ge=0.5, le=200.0)
    tilt_angle_deg: float = Field(default=DEFAULT_TILT_ANGLE_DEG, ge=5.0, le=45.0)
    settle_s: float = Field(default=DEFAULT_SETTLE_S, ge=0.5, le=5.0)
    shake_rounds: list[ShakeRound] = Field(
        default_factory=lambda: [
            ShakeRound(freq_x_hz=2.0, freq_y_hz=2.0),  # balanced
            ShakeRound(freq_x_hz=5.0, freq_y_hz=1.0),  # x_dominant
            ShakeRound(freq_x_hz=1.0, freq_y_hz=5.0),  # y_dominant
        ]
    )
    tilt_axis: Literal["x", "y", "both"] = "both"

    @classmethod
    def from_state(cls, state: "SessionState") -> "SimParams":
        """Create SimParams from current SessionState settings.

        Uses user's actual settings as R1 starting point (no forced minimum).
        VLM-suggested params for R2/R3 are clamped separately in tournament.py.
        """
        return cls(
            shake_amplitude_n=state.shake_amplitude_n,
            tilt_angle_deg=state.tilt_angle_deg,
            settle_s=state.settle_s,
        )

    @staticmethod
    def adaptive_start_amplitude(box: "Box", target_g: float = 0.1) -> float:
        """Calculate R1 starting shake amplitude based on per-box physics.

        Each box receives this force individually (per-box forcing).
        target_g=0.1 → 0.1g lateral acceleration per box.
        EUMOS 40509 uses 0.5g for road transport certification.

        Light boxes (3kg):  ~2.9N  — gentle differentiation
        Medium boxes (10kg): ~9.8N — moderate stress
        Heavy boxes (25kg):  ~24.5N — significant force
        """
        force = box.weight_kg * 9.81 * target_g
        return max(2.0, min(100.0, round(force, 1)))

    def auto_adjust(self, avg_score: float = 50.0) -> "SimParams":
        """Return new params with score-adaptive difficulty adjustment (fallback).

        avg_score > 70 (ceiling): patterns too stable → increase difficulty
        avg_score < 30 (floor):   patterns all failing → decrease difficulty
        mid-range:                 gentle increase to probe differentiation
        """
        if avg_score > 70:
            shake_mult, tilt_delta = 1.15, 1.0
        elif avg_score < 30:
            shake_mult, tilt_delta = 0.85, -1.0
        else:
            shake_mult, tilt_delta = 1.15, 1.5
        return SimParams(
            shake_amplitude_n=max(2.0, min(200.0, self.shake_amplitude_n * shake_mult)),
            tilt_angle_deg=max(5.0, min(45.0, self.tilt_angle_deg + tilt_delta)),
            settle_s=self.settle_s,
            shake_rounds=self.shake_rounds,
            tilt_axis=self.tilt_axis,
        )


class TournamentRound(BaseModel):
    """Result of a single tournament elimination round."""

    round_number: int
    params: SimParams
    scores: list[PatternScore] = Field(default_factory=list)
    survivors: list[str] = Field(default_factory=list)
    eliminated: list[str] = Field(default_factory=list)
    tune_reasoning: str = ""


class SessionState(BaseModel):
    """Tracks the full dashboard state across tabs.

    Used with NiceGUI app.storage.tab for per-tab persistence.
    """

    model_config = {"arbitrary_types_allowed": True}

    box: Box = Field(
        default_factory=lambda: Box(length_mm=400, width_mm=300, height_mm=200, weight_kg=10.0)
    )
    pallet_preset: str = "EUR"
    max_layers: int = Field(default=5, ge=1, le=20)
    selected_pattern: str = ""
    status: PipelineStatus = PipelineStatus.IDLE
    error_message: str = ""

    # Simulation parameters
    settle_s: float = Field(default=DEFAULT_SETTLE_S, ge=0.5, le=5.0)
    shake_amplitude_n: float = Field(default=DEFAULT_SHAKE_AMPLITUDE_N, ge=0.5, le=200.0)
    tilt_angle_deg: float = Field(default=DEFAULT_TILT_ANGLE_DEG, ge=5.0, le=45.0)

    # Pattern generation results (pattern_name -> PatternResult)
    pattern_results: dict[str, PatternResult] = Field(default_factory=dict)

    # Simulation results (pattern_name -> PatternScore)
    scores: dict[str, PatternScore] = Field(default_factory=dict)

    # AI recommendation results
    ai_recommendation: str = ""  # AI's top recommended pattern name
    ai_explanation: str = ""  # AI's natural language explanation

    # AI debug data (prompts and responses for transparency)
    select_prompt: str = ""
    select_response: str = ""
    explain_prompt: str = ""
    explain_response: str = ""

    # Pipeline timing (stage -> seconds)
    pipeline_timings: dict[str, float] = Field(default_factory=dict)

    # Tournament state
    tournament_rounds: list[TournamentRound] = Field(default_factory=list)

    def get_pallet(self) -> Pallet:
        """Get current Pallet from preset name."""
        return Pallet.from_preset(self.pallet_preset)

    def get_sorted_scores(self) -> list[PatternScore]:
        """Get scores sorted by composite_score descending."""
        return sorted(self.scores.values(), key=lambda s: s.composite_score, reverse=True)
