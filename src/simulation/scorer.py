"""Stability scoring and physics test runner.

Shared helpers for simulation tab and comparison tab.
Multi-axis box-direct shake with configurable rounds and worst-case selection.
"""

from src.evaluation.scoring import compute_test_penalty
from src.models.stability import ShakeConfig, StabilityResult
from src.models.state import (
    DEFAULT_SETTLE_S,
    DEFAULT_SHAKE_AMPLITUDE_N,
    DEFAULT_TILT_ANGLE_DEG,
    ShakeRound,
)
from src.simulation.engine import MuJoCoEngine
from src.simulation.stability_test import StabilityTester

_DEFAULT_SHAKE_ROUNDS = [
    ShakeRound(freq_x_hz=2.0, freq_y_hz=2.0),  # balanced
    ShakeRound(freq_x_hz=5.0, freq_y_hz=1.0),  # x_dominant
    ShakeRound(freq_x_hz=1.0, freq_y_hz=5.0),  # y_dominant
]


def _shake_configs_from_rounds(
    rounds: list[ShakeRound], shake_amplitude_n: float
) -> list[ShakeConfig]:
    """Convert ShakeRound list to ShakeConfig list for stability testing.

    Frequency choices based on transport vibration research:
    - 2 Hz: air-ride truck suspension resonance (Singh 2006)
    - 5 Hz: leaf-spring truck / forklift resonance peak (Virginia Tech CPULD)

    Box-direct forcing: amplitude ramps from 1/5 to full over 5 steps.
    """
    base = dict(
        amplitude_steps=5,
        amplitude_start_n=shake_amplitude_n / 5,
        duration_per_step_s=2.0,
        amplitude_end_n=shake_amplitude_n,
    )
    return [
        ShakeConfig(frequency_x_hz=r.freq_x_hz, frequency_y_hz=r.freq_y_hz, **base) for r in rounds
    ]


def run_physics(
    xml: str,
    box_names: list[str],
    settle_s: float = DEFAULT_SETTLE_S,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
    tilt_angle_deg: float = DEFAULT_TILT_ANGLE_DEG,
    shake_rounds: list[ShakeRound] | None = None,
    tilt_axis: str = "both",
) -> tuple[StabilityResult, StabilityResult]:
    """Run shake + tilt stability tests synchronously.

    Runs shake rounds (default: balanced, X-dominant, Y-dominant) with
    box-direct forcing and keeps the worst-case result.
    Designed to be called via asyncio.to_thread().
    Default tilt 15° per ISTA-3 transport standard (22° = emergency braking).

    Args:
        shake_rounds: List of ShakeRound configs. Defaults to 3-round standard suite.
        tilt_axis: "x", "y", or "both" (worst-case). Passed to run_tilt_test.
    """
    if shake_rounds is None:
        shake_rounds = _DEFAULT_SHAKE_ROUNDS

    engine = MuJoCoEngine()

    # Multi-axis shake: run configured rounds, keep worst
    worst_shake: StabilityResult | None = None
    worst_penalty = -1.0
    for cfg in _shake_configs_from_rounds(shake_rounds, shake_amplitude_n):
        engine.load_scene(xml)
        engine.step_seconds(settle_s)
        tester = StabilityTester(engine)
        result = tester.run_shake_test(box_names, cfg)
        penalty = compute_test_penalty(result)
        if penalty > worst_penalty:
            worst_penalty = penalty
            worst_shake = result

    # Tilt test (dual-axis, worst-case)
    engine.load_scene(xml)
    engine.step_seconds(settle_s)
    tester = StabilityTester(engine)
    tilt = tester.run_tilt_test(
        box_names, max_angle_deg=tilt_angle_deg, duration_s=2.0, axis=tilt_axis
    )

    engine.close()
    assert worst_shake is not None
    return worst_shake, tilt


def run_physics_with_recording(
    xml: str,
    box_names: list[str],
    settle_s: float = DEFAULT_SETTLE_S,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
    tilt_angle_deg: float = DEFAULT_TILT_ANGLE_DEG,
    capture_interval: int = 100,
    shake_rounds: list[ShakeRound] | None = None,
    tilt_axis: str = "both",
    width: int = 640,
    height: int = 480,
    edges: bool = False,
) -> tuple[StabilityResult, StabilityResult, bytes, bytes]:
    """Run shake/tilt tests with frame recording for GIF generation.

    Uses engine.on_step callback (AD-1) — no physics loop duplication.
    Runs shake rounds, keeps worst-case result and its GIF.
    Returns (shake_result, tilt_result, shake_gif_bytes, tilt_gif_bytes).

    Args:
        shake_rounds: List of ShakeRound configs. Defaults to 3-round standard suite.
        tilt_axis: "x", "y", or "both" (worst-case). Passed to run_tilt_test.
        width: GIF frame width in pixels.
        height: GIF frame height in pixels.
        edges: If True, overlay geom-boundary edges (wireframe-like) on each frame.
    """
    from src.simulation.recorder import FrameRecorder

    if shake_rounds is None:
        shake_rounds = _DEFAULT_SHAKE_ROUNDS

    engine = MuJoCoEngine()
    recorder = FrameRecorder(
        engine, capture_interval=capture_interval, width=width, height=height, edges=edges
    )

    # Multi-axis shake with recording: run configured rounds, keep worst + its GIF
    worst_shake: StabilityResult | None = None
    worst_penalty = -1.0
    worst_shake_gif = b""
    for cfg in _shake_configs_from_rounds(shake_rounds, shake_amplitude_n):
        recorder.reset()
        engine.load_scene(xml)
        engine.step_seconds(settle_s)
        engine.on_step = recorder.on_step
        tester = StabilityTester(engine)
        result = tester.run_shake_test(box_names, cfg)
        penalty = compute_test_penalty(result)
        if penalty > worst_penalty:
            worst_penalty = penalty
            worst_shake = result
            worst_shake_gif = recorder.to_gif_bytes()

    # Tilt test with recording (fresh scene)
    recorder.reset()
    engine.load_scene(xml)
    engine.step_seconds(settle_s)
    engine.on_step = recorder.on_step  # AD-6: explicit reassignment for safety
    tester = StabilityTester(engine)
    tilt = tester.run_tilt_test(
        box_names, max_angle_deg=tilt_angle_deg, duration_s=2.0, axis=tilt_axis
    )
    tilt_gif = recorder.to_gif_bytes()

    engine.on_step = None
    engine.close()
    assert worst_shake is not None
    return worst_shake, tilt, worst_shake_gif, tilt_gif


def run_physics_with_snapshot(
    xml: str,
    box_names: list[str],
    settle_s: float = DEFAULT_SETTLE_S,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
    tilt_angle_deg: float = DEFAULT_TILT_ANGLE_DEG,
    camera_name: str = "iso_view",
    width: int = 640,
    height: int = 480,
    shake_rounds: list[ShakeRound] | None = None,
    tilt_axis: str = "both",
) -> tuple[StabilityResult, StabilityResult, bytes, bytes]:
    """Run physics and capture post-shake and post-tilt PNG snapshots.

    Runs shake rounds, keeps worst-case result and its snapshot.
    Unlike render_pattern_topview() which renders initial state,
    this captures the scene AFTER physics simulation showing actual
    toppled/displaced boxes.

    Args:
        shake_rounds: List of ShakeRound configs. Defaults to 3-round standard suite.
        tilt_axis: "x", "y", or "both" (worst-case). Passed to run_tilt_test.
    """
    from src.simulation.camera import CameraManager

    if shake_rounds is None:
        shake_rounds = _DEFAULT_SHAKE_ROUNDS

    engine = MuJoCoEngine()

    # Multi-axis shake: run configured rounds, keep worst + its snapshot
    worst_shake: StabilityResult | None = None
    worst_penalty = -1.0
    worst_shake_png = b""
    for cfg in _shake_configs_from_rounds(shake_rounds, shake_amplitude_n):
        engine.load_scene(xml)
        engine.step_seconds(settle_s)
        tester = StabilityTester(engine)
        result = tester.run_shake_test(box_names, cfg)
        penalty = compute_test_penalty(result)
        if penalty > worst_penalty:
            worst_penalty = penalty
            worst_shake = result
            cam = CameraManager(engine.model, engine.data)
            worst_shake_png = cam.render(camera_name, width=width, height=height)

    # Tilt test + capture post-tilt state (fresh scene)
    engine.load_scene(xml)
    engine.step_seconds(settle_s)
    tester = StabilityTester(engine)
    tilt = tester.run_tilt_test(
        box_names, max_angle_deg=tilt_angle_deg, duration_s=2.0, axis=tilt_axis
    )
    cam = CameraManager(engine.model, engine.data)
    post_tilt_png = cam.render(camera_name, width=width, height=height)

    engine.close()
    assert worst_shake is not None
    return worst_shake, tilt, worst_shake_png, post_tilt_png


def compute_stability_score(
    shake: StabilityResult,
    tilt: StabilityResult,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
) -> float:
    """Compute 0-100 stability score from 2 test results.

    Delegates to scoring.compute_stability_score for single source of truth.
    """
    from src.evaluation.scoring import compute_stability_score as _eval_compute

    return _eval_compute(shake, tilt, shake_amplitude_n=shake_amplitude_n)
