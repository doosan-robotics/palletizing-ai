"""Standalone simulation action functions for the 3D View tab."""

from __future__ import annotations

from typing import TYPE_CHECKING

from nicegui import ui

from src.evaluation.scoring import compute_penalty_detail
from src.models.state import PipelineStatus, SessionState, effective_shake_amplitude
from src.patterns.registry import PatternRegistry
from src.visualization.dashboard import render_sim_results
from src.visualization.sim_runner import background_record_replay, run_single_simulation

if TYPE_CHECKING:
    from src.visualization.view_tab import ViewTab


async def run_simulation(
    state: SessionState,
    vt: ViewTab,
    gif_cache: dict[str, tuple[bytes, bytes]],
    sim_generation: int,
    generation_ref: list[int],
    recording_task_holder: list,
    comparison_panel=None,
) -> None:
    """Run shake/tilt tests on selected pattern with step-by-step progress."""
    if not state.selected_pattern:
        return

    vt.run_btn.props("disable")
    state.status = PipelineStatus.SIMULATING
    vt.sim_spinner.set_visibility(True)
    vt.sim_container.clear()

    try:
        name = state.selected_pattern
        box = state.box
        pallet = state.get_pallet()
        pattern = PatternRegistry.get(name)
        vt.sim_status.set_text("[1/3] Generating pattern...")
        result = pattern.generate(box, pallet, max_layers=state.max_layers)
        state.pattern_results[name] = result
        effective_amp = effective_shake_amplitude(state.shake_amplitude_n, box)

        vt.sim_status.set_text(f"[2/3] Simulating {result.total_boxes} boxes...")
        score = await run_single_simulation(
            name,
            result,
            box,
            pallet,
            state.settle_s,
            effective_amp,
            state.tilt_angle_deg,
        )
        vt.sim_status.set_text("[3/3] Computing results...")
        state.scores[name] = score
        if vt.info_hud:
            vt.info_hud.update_score(score.composite_score)
        penalty_detail = compute_penalty_detail(score.shake_result, score.tilt_result)
        with vt.sim_container:
            render_sim_results(
                score,
                score.shake_result,
                score.tilt_result,
                penalty_detail,
                result.utilization,
                result.num_layers,
            )

        state.status = PipelineStatus.COMPLETE
        if vt.intro_visible:
            vt.hide_intro()
        if comparison_panel is not None:
            comparison_panel.refresh()

        from nicegui import background_tasks  # AD-1

        recording_task_holder[0] = background_tasks.create(
            background_record_replay(
                name,
                result,
                box,
                pallet,
                state.settle_s,
                effective_amp,
                state.tilt_angle_deg,
                gif_cache,
                vt.sim_container,
                sim_generation,
                generation_ref,
            )
        )
        all_ok = all(r.toppled_count == 0 for r in [score.shake_result, score.tilt_result])
        vt.sim_status.set_text(
            f"Done: {result.total_boxes} boxes — {'ALL STABLE' if all_ok else 'TOPPLES DETECTED'}"
        )
    except Exception as e:
        state.status = PipelineStatus.ERROR
        state.error_message = str(e)
        if "MuJoCo" in type(e).__name__ or "mujoco" in str(e).lower():
            msg = "Physics simulation failed. Try reducing box count or layers."
        elif isinstance(e, ImportError):
            msg = "Required dependencies not installed."
        else:
            msg = f"Unexpected error: {type(e).__name__}"
        vt.sim_status.set_text(msg)
        ui.notify(f"Simulation failed: {msg}", type="negative")
    finally:
        vt.sim_spinner.set_visibility(False)
        vt.run_btn.props(remove="disable")


def restore_cached_results(
    name: str,
    state: SessionState,
    vt: ViewTab,
    gif_cache: dict[str, tuple[bytes, bytes]],
) -> None:
    """Show cached simulation results for pattern, or clear if none."""
    vt.sim_container.clear()
    cached = state.scores.get(name)
    if not cached:
        vt.sim_status.set_text("Ready")
        return
    # Regenerate PatternResult for utilization/layers (deterministic, <10ms)
    result = state.pattern_results.get(name)
    if not result:
        patt = PatternRegistry.get(name)
        result = patt.generate(state.box, state.get_pallet(), max_layers=state.max_layers)
        state.pattern_results[name] = result
    penalty_detail = compute_penalty_detail(cached.shake_result, cached.tilt_result)
    with vt.sim_container:
        render_sim_results(
            cached,
            cached.shake_result,
            cached.tilt_result,
            penalty_detail,
            result.utilization,
            result.num_layers,
        )
        entry = gif_cache.get(name)
        if entry and any(entry):
            from src.visualization.dashboard import render_replay_inline

            shake_gif, tilt_gif = entry
            render_replay_inline(shake_gif, tilt_gif)
    all_ok = all(
        r.toppled_count == 0 for r in [cached.shake_result, cached.tilt_result] if r is not None
    )
    vt.sim_status.set_text(
        f"Cached: {result.total_boxes} boxes — {'ALL STABLE' if all_ok else 'TOPPLES DETECTED'}"
    )
