"""AI insight cards for the Analysis tab.

Renders three sections explaining the AI's pattern recommendation:
- Winner spotlight (gold-bordered card with gauge + explanation)
- Score comparison (horizontal bars for all patterns)
- Stability grid (compact status mini-cards)
"""

from nicegui import ui

from src.models.state import PatternScore

_GOLD = "#FFD700"
_BLUE = "#2277dd"
_PURPLE = "#aa22aa"


def _has_topple(score: PatternScore) -> bool:
    """Return True if either stability test recorded a topple."""
    return any(
        r is not None and r.toppled_count > 0 for r in [score.shake_result, score.tilt_result]
    )


def _gauge_color(composite: float) -> str:
    """Return Quasar color name for a composite score value."""
    if composite >= 70:
        return "green"
    return "orange" if composite >= 40 else "red"


def build_winner_spotlight(
    container, ai_pick: str, score: PatternScore, explanation: str, key_factors: list[str]
) -> None:
    """Render gold-bordered winner card with gauge, sub-scores, explanation, key factors."""
    with container:
        with (
            ui.card()
            .classes("w-full q-pa-md")
            .style(f"border-left:6px solid {_GOLD}; background:#fffde7;")
        ):
            with ui.row().classes("items-center gap-4 no-wrap q-mb-sm"):
                ui.circular_progress(
                    value=score.composite_score / 100,
                    show_value=False,
                    size="72px",
                    color=_gauge_color(score.composite_score),
                ).props('font-size="0"')
                with ui.column().classes("gap-0"):
                    ui.label(ai_pick).classes("text-h6 text-bold")
                    ui.label("AI Top Recommendation").classes("text-caption text-grey-7")
                    ui.label(f"Composite: {score.composite_score:.0f} / 100").classes(
                        "text-subtitle2"
                    ).style(f"color:{_GOLD};")

            with ui.column().classes("w-full gap-0 q-mb-sm"):
                with ui.row().classes("items-center no-wrap"):
                    ui.label("Stability").classes("text-caption text-grey-7")
                    ui.space()
                    ui.label(f"{score.stability_score:.0f}").classes("text-caption text-bold")
                ui.linear_progress(
                    value=score.stability_score / 100, show_value=False, color="blue"
                ).classes("w-full")
                with ui.row().classes("items-center no-wrap q-mt-xs"):
                    ui.label("Space").classes("text-caption text-grey-7")
                    ui.space()
                    ui.label(f"{score.space_score:.0f}").classes("text-caption text-bold")
                ui.linear_progress(
                    value=score.space_score / 100, show_value=False, color="purple"
                ).classes("w-full")

            ui.separator().classes("q-my-sm")
            ui.label("AI Explanation").classes("text-subtitle2 text-bold q-mb-xs")
            ui.label(explanation).classes("text-body2 text-grey-9")

            if key_factors:
                ui.separator().classes("q-my-sm")
                ui.label("Key Decision Factors").classes("text-subtitle2 text-bold q-mb-xs")
                with ui.row().classes("flex-wrap gap-2"):
                    for factor in key_factors:
                        ui.chip(factor, icon="lightbulb", color="amber").props("outline")


def build_score_comparison(container, scores: list[PatternScore], ai_pick: str) -> None:
    """Render horizontal bar chart for all patterns sorted by composite score.

    AI-picked row has gold background. Toppled patterns show a warning icon.
    """
    with container:
        with ui.card().classes("w-full q-pa-md"):
            for score in scores:
                row_bg = "background:#fff9c4;" if score.pattern_name == ai_pick else ""
                with ui.row().classes("items-center no-wrap w-full gap-2 q-py-xs").style(row_bg):
                    ui.label(score.pattern_name).classes("text-caption text-bold").style(
                        "min-width:130px;"
                    )
                    with ui.column().classes("gap-0 flex-grow"):
                        ui.linear_progress(
                            value=score.stability_score / 100, show_value=False, color="blue"
                        ).style("height:6px; background:#bbdefb;")
                        ui.linear_progress(
                            value=score.space_score / 100, show_value=False, color="purple"
                        ).style("height:6px; background:#e1bee7; margin-top:2px;")
                    ui.label(f"{score.composite_score:.0f}").classes(
                        "text-caption text-bold"
                    ).style("min-width:28px; text-align:right;")
                    if _has_topple(score):
                        ui.icon("warning", color="orange").classes("text-sm")
                    else:
                        ui.label("").style("min-width:20px;")

            # Range summary row
            if scores:
                best_s = max(scores, key=lambda s: s.composite_score)
                worst_s = min(scores, key=lambda s: s.composite_score)
                avg = sum(s.composite_score for s in scores) / len(scores)
                delta = best_s.composite_score - worst_s.composite_score
                with ui.row().classes("items-center gap-2 q-mt-xs"):
                    ui.label(
                        f"Range: {best_s.pattern_name} ({best_s.composite_score:.0f})"
                        f" → {worst_s.pattern_name} ({worst_s.composite_score:.0f})"
                        f"  Δ{delta:.0f} pts  avg {avg:.0f}"
                    ).classes("text-caption text-grey-7")

            ui.separator().classes("q-my-xs")
            with ui.row().classes("gap-4 q-mt-xs"):
                with ui.row().classes("items-center gap-1"):
                    ui.element("div").style(
                        f"width:16px;height:6px;background:{_BLUE};border-radius:2px;"
                    )
                    ui.label("Stability").classes("text-caption")
                with ui.row().classes("items-center gap-1"):
                    ui.element("div").style(
                        f"width:16px;height:6px;background:{_PURPLE};border-radius:2px;"
                    )
                    ui.label("Space").classes("text-caption")
                with ui.row().classes("items-center gap-1"):
                    ui.icon("warning", color="orange").classes("text-sm")
                    ui.label("Topple detected").classes("text-caption")


def build_stability_grid(container, scores: list[PatternScore]) -> None:
    """Render compact mini-cards: name, STABLE/TOPPLED chip, displacement, box count."""
    with container:
        with ui.row().classes("flex-wrap gap-2 w-full"):
            for score in scores:
                toppled = _has_topple(score)
                card_bg = "#e8f5e9" if not toppled else "#ffebee"
                chip_color = "green" if not toppled else "red"
                chip_label = "STABLE" if not toppled else "TOPPLED"
                chip_icon = "check_circle" if not toppled else "error"

                max_disp = 0.0
                survived = total = 0
                for result in [score.shake_result, score.tilt_result]:
                    if result is not None:
                        if result.max_displacement_mm > max_disp:
                            max_disp = result.max_displacement_mm
                        survived = result.survived_count
                        total = result.total_boxes

                with ui.card().classes("q-pa-sm").style(f"background:{card_bg}; min-width:150px;"):
                    ui.label(score.pattern_name).classes("text-caption text-bold")
                    ui.chip(chip_label, icon=chip_icon, color=chip_color).props("dense outline")
                    disp_label = (
                        "negligible"
                        if max_disp < 1
                        else "moderate"
                        if max_disp < 3
                        else "significant"
                    )
                    disp_color = "green" if max_disp < 1 else "orange" if max_disp < 3 else "red"
                    ui.label(f"{max_disp:.1f} mm — {disp_label}").classes(
                        f"text-caption text-{disp_color}"
                    )
                    if total > 0:
                        ui.label(f"{survived}/{total} boxes").classes("text-caption text-grey-7")


def build_ai_insights(
    container,
    scores: list[PatternScore],
    ai_pick: str,
    explanation: str,
    key_factors: list[str],
) -> None:
    """Orchestrate all three AI insight sections inside the given container.

    Args:
        container: NiceGUI context manager (e.g., ui.column or tab panel).
        scores: All PatternScore objects sorted by composite_score descending.
        ai_pick: Name of the AI-selected best pattern.
        explanation: AI natural language explanation (2-3 paragraphs).
        key_factors: 3-5 key decision factors identified by AI.
    """
    winner_score = next((s for s in scores if s.pattern_name == ai_pick), None)
    if winner_score is None and scores:
        winner_score = scores[0]

    with container:
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            ui.icon("emoji_events", color="amber")
            ui.label("AI Recommendation").classes("text-h6 text-bold")
        if winner_score is not None:
            build_winner_spotlight(
                ui.element("div").classes("w-full"), ai_pick, winner_score, explanation, key_factors
            )

        ui.separator().classes("q-my-md")
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            ui.icon("bar_chart", color="blue")
            ui.label("Pattern Comparison").classes("text-h6 text-bold")
        build_score_comparison(ui.element("div").classes("w-full"), scores, ai_pick)

        ui.separator().classes("q-my-md")
        with ui.row().classes("items-center gap-2 q-mb-sm"):
            ui.icon("shield", color="green")
            ui.label("Stability Overview").classes("text-h6 text-bold")
        build_stability_grid(ui.element("div").classes("w-full"), scores)
