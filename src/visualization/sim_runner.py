"""Simulation runner: single-pattern physics scoring extracted from app.py."""

import asyncio

from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import PatternResult
from src.models.state import (
    DEFAULT_SETTLE_S,
    DEFAULT_SHAKE_AMPLITUDE_N,
    DEFAULT_TILT_ANGLE_DEG,
    PatternScore,
)
from src.evaluation.scoring import compute_composite_score, compute_space_score
from src.simulation.scene_builder import build_pattern_scene
from src.simulation.scorer import compute_stability_score, run_physics, run_physics_with_recording


async def run_single_simulation(
    pattern_name: str,
    result: PatternResult,
    box: Box,
    pallet: Pallet,
    settle_s: float = DEFAULT_SETTLE_S,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
    tilt_angle_deg: float = DEFAULT_TILT_ANGLE_DEG,
) -> PatternScore:
    """Run shake/tilt physics on a single pattern and return scored result."""
    xml = build_pattern_scene(box, pallet, result)
    box_names = [f"box_{i}" for i in range(result.total_boxes)]

    shake, tilt = await asyncio.to_thread(
        run_physics,
        xml,
        box_names,
        settle_s,
        shake_amplitude_n,
        tilt_angle_deg,
    )

    stability = compute_stability_score(shake, tilt, shake_amplitude_n)
    space = compute_space_score(result.utilization, result.num_layers)
    composite = compute_composite_score(stability, space)

    return PatternScore(
        pattern_name=pattern_name,
        stability_score=stability,
        space_score=space,
        composite_score=composite,
        shake_result=shake,
        tilt_result=tilt,
    )


async def run_single_with_recording(
    pattern_name: str,
    result: PatternResult,
    box: Box,
    pallet: Pallet,
    settle_s: float = DEFAULT_SETTLE_S,
    shake_amplitude_n: float = DEFAULT_SHAKE_AMPLITUDE_N,
    tilt_angle_deg: float = DEFAULT_TILT_ANGLE_DEG,
) -> tuple[bytes, bytes]:
    """Re-run physics with GIF recording. Returns (shake_gif, tilt_gif)."""
    xml = build_pattern_scene(box, pallet, result)
    box_names = [f"box_{i}" for i in range(result.total_boxes)]
    _, _, shake_gif, tilt_gif = await asyncio.to_thread(
        run_physics_with_recording,
        xml,
        box_names,
        settle_s,
        shake_amplitude_n,
        tilt_angle_deg,
    )
    return shake_gif, tilt_gif


def show_replay_dialog(shake_gif: bytes, tilt_gif: bytes, pattern_name: str) -> None:
    """Open a dialog showing GIF replay. Zero layout disruption."""
    import base64
    from nicegui import ui

    with ui.dialog() as dlg, ui.card().style("min-width: 540px"):
        with ui.row().classes("w-full items-center justify-between"):
            ui.label(f"Simulation Replay: {pattern_name}").classes("text-h6")
            ui.button(icon="close", on_click=dlg.close).props("flat round dense")
        with ui.row().classes("justify-center gap-4"):
            for label, gif in [("Shake Test", shake_gif), ("Tilt Test", tilt_gif)]:
                if gif:
                    with ui.card().classes("q-pa-xs"):
                        ui.label(label).classes("text-caption text-center")
                        b64 = base64.b64encode(gif).decode("ascii")
                        ui.image(f"data:image/gif;base64,{b64}").style(
                            "width:240px; height:180px; border-radius:4px"
                        )
    dlg.open()


async def background_record_replay(
    pattern_name: str,
    result: PatternResult,
    box: Box,
    pallet: Pallet,
    settle_s: float,
    shake_amplitude_n: float,
    tilt_angle_deg: float,
    gif_cache: dict,
    btn_container,
    sim_generation: int,
    generation_ref: list[int],
) -> None:
    """Record simulation GIF in background, add replay button when done.

    Args:
        sim_generation: Generation counter at dispatch time.
        generation_ref: Mutable ref [current_gen] for stale-write guard.
    """
    from nicegui import ui

    name = pattern_name
    try:
        shake_gif, tilt_gif = await run_single_with_recording(
            name,
            result,
            box,
            pallet,
            settle_s,
            shake_amplitude_n,
            tilt_angle_deg,
        )
        # Stale-write guard: discard if a newer simulation started
        if sim_generation != generation_ref[0]:
            return
        gif_cache[name] = (shake_gif, tilt_gif)
        with btn_container:
            from src.visualization.dashboard import render_replay_inline

            render_replay_inline(shake_gif, tilt_gif)
    except Exception as e:
        if sim_generation != generation_ref[0]:
            return
        with btn_container:
            ui.label(f"Replay failed: {e}").classes("text-caption text-grey")
