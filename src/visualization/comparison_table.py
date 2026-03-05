"""Ranked comparison table rendering and summary widgets for the comparison tab."""

import base64
from collections.abc import Callable

from nicegui import ui

from src.models.state import PatternScore
from src.visualization.dashboard import score_color

_COLOR_HEX = {"green": "#4caf50", "blue": "#2196f3", "orange": "#ff9800", "red": "#f44336"}

_RANK_COLORS = {1: "#FFD700", 2: "#C0C0C0", 3: "#CD7F32"}  # gold, silver, bronze
_RANK_ICONS = {1: "emoji_events", 2: "military_tech", 3: "workspace_premium"}


def _score_label(score: float) -> str:
    """Return human-readable interpretation for a score value."""
    if score >= 80:
        return "Excellent"
    if score >= 60:
        return "Good"
    if score >= 40:
        return "Acceptable"
    return "Poor"


def _displacement_category(score: PatternScore) -> tuple[str, str]:
    """Return (label, color) for max displacement across shake/tilt results."""
    max_disp = 0.0
    for result in [score.shake_result, score.tilt_result]:
        if result and result.per_box_displacement_mm:
            max_disp = max(max_disp, max(result.per_box_displacement_mm.values()))
    if max_disp < 1.0:
        return "Negligible", "green"
    if max_disp < 3.0:
        return "Moderate", "orange"
    return "Significant", "red"


def render_ranked_table(
    container: ui.column,
    scores: list[PatternScore],
    thumbnails: dict[str, bytes],
    on_row_click: Callable | None = None,
) -> None:
    """Render ranked pattern table into the given container.

    Args:
        container: NiceGUI column to render into (will be cleared first).
        scores: Sorted list of PatternScore objects (best first).
        thumbnails: Mapping of pattern_name -> PNG bytes for thumbnail display.
        on_row_click: Optional callback(pattern_name) invoked when a row is clicked.
    """
    container.clear()
    if not scores:
        return
    with container:
        # Header row
        with (
            ui.row()
            .classes("items-center w-full no-wrap q-py-xs q-px-sm")
            .style(
                "background: #e0e0e0; border-bottom: 2px solid #bbb; min-height: 32px; font-weight: bold;"
            )
        ):
            ui.label("Rank").classes("text-caption text-bold").style("min-width:28px")
            ui.label("").style("width:48px")  # Thumbnail spacer
            ui.label("").style("min-width:20px")  # Medal spacer
            ui.label("Pattern").classes("text-caption text-bold").style("min-width:130px")
            ui.label("Score").classes("text-caption text-bold").style("min-width:90px")
            ui.label("Stability").classes("text-caption text-bold").style("width:80px")
            ui.label("Space").classes("text-caption text-bold").style("width:80px")
            ui.label("Disp.").classes("text-caption text-bold").style("min-width:70px")
            ui.label("Status").classes("text-caption text-bold").style("min-width:80px")
        for i, s in enumerate(scores, 1):
            toppled = any(
                r is not None and r.toppled_count > 0 for r in [s.shake_result, s.tilt_result]
            )
            bg = ""
            if s.ai_rank and s.ai_rank <= 3:
                bg = f"border-left: 4px solid {_RANK_COLORS[s.ai_rank]};"

            with (
                ui.row()
                .classes("items-center w-full no-wrap q-py-xs q-px-sm")
                .style(
                    f"background: {'#ffebee' if toppled else '#fafafa'}; {bg} "
                    "border-bottom: 1px solid #eee; min-height: 36px; cursor: pointer;"
                )
                .on(
                    "click",
                    lambda _, name=s.pattern_name: on_row_click(name) if on_row_click else None,
                )
            ):
                ui.label(f"#{i}").classes("text-caption text-bold").style("min-width:28px")
                # Pattern thumbnail
                thumb = thumbnails.get(s.pattern_name)
                if thumb:
                    b64 = base64.b64encode(thumb).decode("ascii")
                    ui.image(f"data:image/png;base64,{b64}").style(
                        "width:48px; height:36px; border-radius:3px; object-fit:cover"
                    )
                # AI rank medal
                if s.ai_rank and s.ai_rank in _RANK_ICONS:
                    medal = ui.icon(_RANK_ICONS[s.ai_rank], size="xs").style(
                        f"color:{_RANK_COLORS[s.ai_rank]}"
                    )
                    if s.ai_reasoning:
                        medal.tooltip(s.ai_reasoning[:120])
                else:
                    ui.label("").style("min-width:20px")
                ui.label(s.pattern_name).classes("text-body2 text-bold").style("min-width:130px")
                color_name = score_color(s.composite_score)
                color_hex = _COLOR_HEX.get(color_name, "#666")
                with ui.row().classes("items-center gap-1 no-wrap").style("min-width:90px"):
                    ui.label(f"{s.composite_score:.0f}/100").classes("text-caption text-bold").style(
                        f"color:{color_hex}"
                    )
                    ui.badge(_score_label(s.composite_score), color=color_name).props(
                        "dense outline"
                    )
                with ui.row().classes("items-center gap-1 no-wrap").style("width:80px"):
                    ui.linear_progress(
                        value=s.stability_score / 100, show_value=False, color="blue"
                    ).style("width:60px; height:12px")
                    ui.label(f"{s.stability_score:.0f}").classes("text-caption").style(
                        "font-size:11px"
                    )
                with ui.row().classes("items-center gap-1 no-wrap").style("width:80px"):
                    ui.linear_progress(
                        value=s.space_score / 100, show_value=False, color="purple"
                    ).style("width:60px; height:12px")
                    ui.label(f"{s.space_score:.0f}").classes("text-caption").style("font-size:11px")
                disp_label, disp_color = _displacement_category(s)
                ui.label(disp_label).classes("text-caption").style(
                    f"min-width:70px; color:{_COLOR_HEX.get(disp_color, '#666')}"
                )
                if toppled:
                    ui.chip("TOPPLED", icon="warning", color="red").props("dense outline")
                else:
                    ui.chip("STABLE", icon="check", color="green").props("dense outline")


def render_summary_strip(container: ui.row, scores: list[PatternScore]) -> None:
    """Render summary statistics strip into the given container."""
    if not scores:
        return
    container.clear()
    best = scores[0]
    avg = sum(s.composite_score for s in scores) / len(scores)
    spread = scores[0].composite_score - scores[-1].composite_score
    stable = sum(
        1 for s in scores
        if not any(r and r.toppled_count > 0 for r in [s.shake_result, s.tilt_result])
    )
    ready = sum(
        1 for s in scores
        if s.composite_score >= 60
        and not any(r and r.toppled_count > 0 for r in [s.shake_result, s.tilt_result])
    )
    c = _COLOR_HEX.get(score_color(best.composite_score), "#666")
    with container:
        ui.icon("emoji_events", size="sm").style("color:#FFD700")
        ui.html(f'<b>{best.pattern_name}</b> <span style="color:{c}">'
                f'{best.composite_score:.0f}/100</span>').classes("text-body2")
        ui.separator().props("vertical")
        ui.label(f"Avg {avg:.0f}").classes("text-caption text-grey")
        ui.label(f"Spread {spread:.0f}").classes("text-caption text-grey")
        ui.label(f"Stable {stable}/{len(scores)}").classes("text-caption text-grey")
        ui.separator().props("vertical")
        ui.label(f"{ready} of {len(scores)} deployment-ready (≥60, no topples)").classes(
            "text-caption text-bold"
        )
    container.set_visibility(True)


def render_gif_preview(container: ui.column, gif_cache: dict, pattern_name: str) -> None:
    """Render GIF preview for a pattern into the given container."""
    container.clear()
    entry = gif_cache.get(pattern_name)
    if not entry or not any(entry):
        return
    with container:
        with ui.expansion(f"Simulation Replay: {pattern_name}", icon="slow_motion_video"):
            with ui.row().classes("justify-center gap-4"):
                for label, gif in [("Shake", entry[0]), ("Tilt", entry[1])]:
                    if gif:
                        b64 = base64.b64encode(gif).decode("ascii")
                        with ui.card().classes("q-pa-xs"):
                            ui.label(label).classes("text-caption text-center")
                            ui.image(f"data:image/gif;base64,{b64}").style(
                                "max-width:100%; height:auto"
                            )
