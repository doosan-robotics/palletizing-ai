"""Danger Analysis gallery: post-physics snapshots showing why patterns failed."""

from __future__ import annotations

import base64

from nicegui import ui

from src.models.state import PatternScore


def build_danger_gallery(
    container,
    scores: list[PatternScore],
    best_name: str,
    snapshots: dict[str, tuple[bytes, bytes]],
) -> None:
    """Render danger analysis cards for non-best patterns.

    Shows post-physics snapshots with topple/displacement data to explain
    WHY the AI did not select these patterns.

    Args:
        container: NiceGUI container to render into.
        scores: All pattern scores sorted by composite (descending).
        best_name: Name of the AI-recommended best pattern.
        snapshots: {pattern_name: (post_shake_png, post_tilt_png)} from physics.
    """
    container.clear()
    danger_scores = [
        s for s in scores if s.pattern_name != best_name and s.pattern_name in snapshots
    ]
    # Sort by stability (most dangerous first)
    danger_scores.sort(key=lambda s: s.stability_score)

    if not danger_scores:
        return

    with container:
        ui.label("Why Others Failed").classes("text-h6 q-mt-md")
        ui.label("Physics simulation shows why these patterns are less stable").classes(
            "text-body2 text-grey"
        )

        for score in danger_scores[:4]:
            shake_png, tilt_png = snapshots[score.pattern_name]
            _build_danger_card(score, shake_png, tilt_png)


def _build_danger_card(
    score: PatternScore,
    shake_png: bytes,
    tilt_png: bytes,
) -> None:
    """Single danger analysis card with post-physics snapshot + analysis overlay."""
    toppled = any(
        r is not None and r.toppled_count > 0 for r in [score.shake_result, score.tilt_result]
    )
    border_color = "#cc0000" if toppled else "#cc6600"

    with ui.card().classes("w-full").style(f"border-left: 4px solid {border_color}"):
        with ui.row().classes("items-center gap-4"):
            ui.label(score.pattern_name).classes("text-subtitle1 text-bold")
            ui.label(f"Stability: {score.stability_score:.0f}/100").classes("text-caption")
            if toppled:
                ui.chip("TOPPLED", icon="warning", color="red").props("dense outline")
            else:
                ui.chip("HIGH DISPLACEMENT", icon="trending_up", color="orange").props(
                    "dense outline"
                )

        with ui.row().classes("gap-4"):
            for label, png, result in [
                ("After Shake", shake_png, score.shake_result),
                ("After Tilt", tilt_png, score.tilt_result),
            ]:
                if png:
                    with ui.card().classes("q-pa-xs"):
                        ui.label(label).classes("text-caption text-center")
                        b64 = base64.b64encode(png).decode("ascii")
                        ui.image(f"data:image/png;base64,{b64}").style(
                            "width:280px; border-radius:4px"
                        )
                        if result:
                            ui.label(f"Max disp: {result.max_displacement_mm:.1f}mm").classes(
                                "text-caption"
                            )
                            if result.toppled_count:
                                ui.label(f"{result.toppled_count} boxes toppled").classes(
                                    "text-caption text-red"
                                )

        if score.ai_reasoning:
            ui.label(score.ai_reasoning[:150]).classes("text-body2 text-grey-8 q-mt-xs")
