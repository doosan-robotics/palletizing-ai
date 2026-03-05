"""Image render helpers for the AI Analysis tab: VLM input, gallery, replay, danger."""

from __future__ import annotations

import base64
import logging

from nicegui import ui

from src.models.state import PatternScore, SessionState
from src.pipeline.runner import PipelineRunner
from src.visualization.animation import SimulationReplay

logger = logging.getLogger(__name__)


def friendly_error(e: Exception) -> str:
    """Map common pipeline exceptions to user-friendly messages."""
    msg = str(e).lower()
    if "connection" in msg or "refused" in msg:
        return "Cannot connect to AI model — check if Ollama is running"
    if "timeout" in msg:
        return "AI model timed out — try again or check server load"
    if "model" in msg and "not found" in msg:
        return "AI model not found — run 'ollama pull qwen3-vl:8b'"
    if "out of memory" in msg or "oom" in msg:
        return "Out of memory — try reducing pattern count or box layers"
    return str(e)[:100]


def _score_key(scores: dict[str, PatternScore], name: str) -> float:
    """Return composite_score for name, defaulting to 0.0."""
    return scores.get(
        name,
        PatternScore(pattern_name=name, stability_score=0, space_score=0, composite_score=0),
    ).composite_score


def render_vlm_input_section(
    container: ui.column,
    pattern_renders: dict[str, bytes],
    scores: dict[str, PatternScore],
    best_name: str | None,
) -> None:
    """Render the VLM Input section showing all renders Cosmos analyzed.

    Thumbnails are 100x75px. AI-selected pattern gets a gold border and star.

    Args:
        container: Target NiceGUI container.
        pattern_renders: Map of pattern name -> PNG bytes.
        scores: Map of pattern name -> PatternScore.
        best_name: AI-selected best pattern name (gets gold border + star).
    """
    if not pattern_renders:
        return
    sorted_names = sorted(pattern_renders, key=lambda n: _score_key(scores, n), reverse=True)
    with container:
        with ui.card().classes("w-full q-pa-md").style("background:#f3e5f5;"):
            with ui.row().classes("items-center gap-2 q-mb-sm"):
                ui.icon("visibility", color="deep-purple")
                ui.label("VLM Input — Cosmos Reason2 analyzed these renders").classes(
                    "text-h6 text-bold text-deep-purple"
                )
            with ui.row().classes("flex-wrap gap-2 justify-center q-mb-sm"):
                for name in sorted_names:
                    png = pattern_renders[name]
                    is_best = name == best_name
                    border = "3px solid #FFD700" if is_best else "1px solid #e0e0e0"
                    b64 = base64.b64encode(png).decode("ascii")
                    lbl_class = (
                        "text-caption text-center text-bold"
                        if is_best
                        else "text-caption text-center"
                    )
                    with ui.column().classes("items-center"):
                        ui.image(f"data:image/png;base64,{b64}").style(
                            f"width:100px; height:75px; border-radius:4px; border:{border};"
                        )
                        ui.label(f"⭐ {name}" if is_best else name).classes(lbl_class)
            ui.separator().classes("q-my-xs")
            with ui.row().classes("items-center gap-2"):
                ui.label("10 top-view MuJoCo renders + physics metrics").classes(
                    "text-caption text-grey-7"
                )
                if best_name:
                    ui.label("→").classes("text-caption text-grey-5")
                    ui.label(f"Cosmos selected: ⭐ {best_name}").classes(
                        "text-caption text-bold text-deep-purple"
                    )


def render_pattern_gallery(
    container: ui.column,
    pattern_renders: dict[str, bytes],
    scores: dict[str, PatternScore],
    best_name: str | None,
) -> None:
    """Render pattern gallery — delegates to VLM input section to avoid duplication."""
    pass  # Merged into render_vlm_input_section


async def record_gif_replay(
    state: SessionState,
    runner: PipelineRunner,
    best_name: str | None,
    gif_cache: dict,
    gif_container: ui.column,
    ai_log: ui.log,
    ai_status: ui.label,
) -> None:
    """Re-simulate best pattern and display GIF replay (non-fatal).

    Args:
        state: Current session state.
        runner: Pipeline runner with record_best_replay method.
        best_name: AI-selected pattern name.
        gif_cache: Cache dict to store (shake_gif, tilt_gif).
        gif_container: NiceGUI container for GIF display.
        ai_log: Log widget for progress messages.
        ai_status: Status label widget.
    """
    if not best_name or not state.pattern_results:
        return
    ai_log.push(f"[REPLAY] Recording {best_name} simulation...")
    ai_status.set_text(f"Recording {best_name} replay...")
    try:
        pallet = state.get_pallet()
        shake_gif, tilt_gif = await runner.record_best_replay(
            state.box, pallet, best_name, state.pattern_results
        )
        gif_cache[best_name] = (shake_gif, tilt_gif)
        ai_log.push("[REPLAY] Recording complete")
        if shake_gif or tilt_gif:
            with gif_container:
                SimulationReplay().build(shake_gif, tilt_gif)
    except Exception as e:
        ai_log.push(f"[REPLAY] Recording failed (non-fatal): {e}")


async def run_danger_analysis(
    state: SessionState,
    runner: PipelineRunner,
    scores: dict[str, PatternScore],
    sorted_scores: list[PatternScore],
    best_name: str | None,
    danger_container: ui.column,
    ai_log: ui.log,
    ai_status: ui.label,
) -> None:
    """Capture danger snapshots and render gallery (non-fatal).

    Args:
        state: Current session state.
        runner: Pipeline runner with capture_danger_snapshots.
        scores: Pattern name to PatternScore map.
        sorted_scores: Scores sorted by composite_score descending.
        best_name: AI-selected pattern name.
        danger_container: NiceGUI container for danger gallery.
        ai_log: Log widget for progress messages.
        ai_status: Status label widget.
    """
    if not best_name or not state.pattern_results:
        return
    try:
        ai_log.push("[DANGER] Capturing danger analysis...")
        ai_status.set_text("Analyzing dangerous patterns...")
        snapshots = await runner.capture_danger_snapshots(
            state.box, state.get_pallet(), scores, best_name
        )
        from src.visualization.danger_gallery import build_danger_gallery

        build_danger_gallery(danger_container, sorted_scores, best_name, snapshots)
        ai_log.push(f"[DANGER] {len(snapshots)} patterns analyzed")
    except Exception as e:
        ai_log.push(f"[DANGER] Analysis failed (non-fatal): {e}")
