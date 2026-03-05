"""Widget helpers for the AI Analysis tab: stepper, override badge, header, timing, debug."""

from __future__ import annotations

from nicegui import ui

from src.models.state import PatternScore

# Pipeline stage definitions: (stage_key, display_name, icon, subtitle)
STAGES = [
    ("generate", "GENERATE", "settings_suggest", "10 patterns"),
    ("simulate", "SIMULATE", "science", "MuJoCo physics"),
    ("select", "SELECT", "auto_awesome", "Cosmos VLM"),
    ("explain", "EXPLAIN", "chat", "AI explanation"),
]

STAGE_KEYS = [s[0] for s in STAGES]


def render_stage_stepper(
    container: ui.row,
    active_stage: str | None,
    completed_stages: set[str],
) -> None:
    """Render horizontal 4-step pipeline stepper inside container.

    Clears and repopulates container on every call.

    Args:
        container: NiceGUI row to clear and repopulate.
        active_stage: Currently running stage key, or None.
        completed_stages: Set of stage keys that are done.
    """
    container.clear()
    with container:
        with ui.row().classes("items-stretch gap-3 w-full justify-center q-py-sm"):
            for key, label, icon, subtitle in STAGES:
                is_done = key in completed_stages
                is_active = key == active_stage
                if is_done:
                    card_style = "border:2px solid #4caf50; background:#e8f5e9;"
                    icon_color = "green"
                    status_icon: str | None = "check_circle"
                    text_class = "text-green"
                elif is_active:
                    card_style = "border:2px solid #2196f3; background:#e3f2fd;"
                    icon_color = "blue"
                    status_icon = None
                    text_class = "text-blue"
                else:
                    card_style = "border:2px solid #bdbdbd; background:#fafafa;"
                    icon_color = "grey"
                    status_icon = None
                    text_class = "text-grey-6"

                with (
                    ui.card()
                    .classes("items-center q-pa-sm")
                    .style(f"min-width:110px; {card_style}")
                ):
                    with ui.column().classes("items-center gap-1"):
                        ui.icon(icon, color=icon_color).classes("text-xl")
                        ui.label(label).classes(f"text-caption text-bold {text_class}")
                        ui.label(subtitle).classes("text-caption text-grey-6")
                        if is_done and status_icon:
                            ui.icon(status_icon, color="green").classes("text-sm")
                        elif is_active:
                            ui.spinner("dots", size="sm", color="blue")
                        else:
                            ui.label("").style("height:16px;")


def render_ai_override_badge(
    container: ui.column,
    best_name: str,
    sorted_scores: list[PatternScore],
    ai_reasoning: str = "",
) -> None:
    """Render AI Override badge when AI picked a non-physics-#1 pattern.

    Args:
        container: Target container shown before the winner spotlight.
        best_name: AI-selected pattern name.
        sorted_scores: All scores sorted by composite_score descending.
        ai_reasoning: AI reasoning text (shown in badge, truncated to 150 chars).
    """
    if not sorted_scores or best_name == sorted_scores[0].pattern_name:
        return
    ai_rank = next(
        (i + 1 for i, s in enumerate(sorted_scores) if s.pattern_name == best_name), None
    )
    rank_str = f"rank #{ai_rank}" if ai_rank else "lower rank"
    with container:
        with (
            ui.card()
            .classes("w-full q-pa-sm q-mb-sm")
            .style("background:#fff3e0; border-left:4px solid #ff9800;")
        ):
            with ui.row().classes("items-center gap-2 no-wrap"):
                ui.icon("bolt", color="orange").classes("text-lg")
                with ui.column().classes("gap-0"):
                    ui.label(f"AI OVERRIDE — Selected {rank_str} over physics #1").classes(
                        "text-caption text-bold text-orange"
                    )
                    reason_text = (
                        ai_reasoning[:150]
                        if ai_reasoning
                        else "AI chose stability characteristics over raw score"
                    )
                    ui.label(reason_text).classes("text-caption text-grey-7")


def render_ai_recommendation_header(
    container: ui.column,
    best_name: str | None,
    explanation: str,
) -> None:
    """Render the big AI Recommendation banner at the top of results.

    Args:
        container: Target NiceGUI container.
        best_name: AI-selected pattern name.
        explanation: AI explanation text (truncated to 300 chars).
    """
    if not best_name:
        return
    gradient = "background: linear-gradient(135deg,#ede7f6,#e8eaf6);"
    border = "border-left:6px solid #7c4dff;"
    with container:
        with ui.card().classes("w-full q-pa-md").style(f"{gradient} {border}"):
            with ui.row().classes("items-center gap-3 q-mb-sm"):
                ui.icon("emoji_events", color="deep-purple").classes("text-2xl")
                with ui.column().classes("gap-0"):
                    ui.label("Cosmos Reason2 recommends").classes("text-caption text-grey-7")
                    ui.label(best_name).classes("text-h5 text-bold text-deep-purple")
            if explanation:
                snippet = explanation[:300] + ("..." if len(explanation) > 300 else "")
                ui.label(snippet).classes("text-body2 text-grey-8")


def render_timing_card(container: ui.column, timings: dict[str, float]) -> None:
    """Render pipeline timing grid card (5 columns: generate/simulate/select/explain/total).

    Args:
        container: Target NiceGUI container.
        timings: Map of stage name -> elapsed seconds.
    """
    if not timings:
        return
    with container:
        with ui.card().classes("w-full"):
            ui.label("Pipeline Timing").classes("text-h6")
            with ui.grid(columns=6).classes("w-full gap-2 text-center"):
                for stage in ("generate", "round1", "round2", "round3", "explain", "total"):
                    with ui.column().classes("items-center"):
                        secs = timings.get(stage, 0.0)
                        color = "text-orange" if stage == "total" else "text-primary"
                        ui.label(f"{secs:.1f}s").classes(f"text-h5 font-bold {color}")
                        ui.label(stage.upper()).classes("text-caption text-grey")


def render_debug_panel(
    container: ui.column,
    select_prompt: str,
    select_response: str,
    explain_prompt: str,
    explain_response: str,
    ai_recommendation: str | None,
) -> None:
    """Render AI Debug expansion panel with SELECT/EXPLAIN prompts and responses.

    Args:
        container: Target NiceGUI container (cleared before rendering).
        select_prompt: Raw SELECT stage prompt text.
        select_response: Raw SELECT stage response JSON.
        explain_prompt: Raw EXPLAIN stage prompt text.
        explain_response: Raw EXPLAIN stage response JSON.
        ai_recommendation: Parsed best pattern name (shown in SELECT response).
    """
    container.clear()
    with container:
        with ui.expansion("AI Debug", icon="bug_report").classes("w-full"):
            if select_prompt:
                with ui.expansion("SELECT Prompt", icon="input").classes("w-full"):
                    ui.code(select_prompt, language="json").classes("w-full")
            if select_response:
                with ui.expansion("SELECT Response", icon="output").classes("w-full"):
                    ui.code(select_response, language="json").classes("w-full")
                    if ai_recommendation:
                        ui.label(f"Parsed: best={ai_recommendation}").classes("text-caption")
            if explain_prompt:
                with ui.expansion("EXPLAIN Prompt", icon="input").classes("w-full"):
                    ui.code(explain_prompt, language="json").classes("w-full")
            if explain_response:
                with ui.expansion("EXPLAIN Response", icon="output").classes("w-full"):
                    ui.code(explain_response, language="json").classes("w-full")


# Re-export tournament widgets (live in ai_tab_tournament.py to keep this file under 300 lines)
from src.visualization.ai_tab_tournament import (  # noqa: E402
    ROUND_STAGES,
    render_round_result_card,
    render_round_stepper,
)

__all__ = [
    "ROUND_STAGES",
    "render_round_result_card",
    "render_round_stepper",
]


def extract_key_factors(explanation: str) -> list[str]:
    """Extract key factors from AI explanation text as short phrases (max 4).

    Scans sentences for stability/interlock/displacement/topple/space/layer keywords.

    Args:
        explanation: Raw AI explanation string.

    Returns:
        Up to 4 short sentence fragments containing decision-relevant keywords.
    """
    if not explanation:
        return []
    factors: list[str] = []
    keywords = ["stability", "interlock", "displacement", "topple", "space", "layer"]
    for sentence in explanation.replace("\n", " ").split(". "):
        sentence = sentence.strip().rstrip(".")
        if any(kw in sentence.lower() for kw in keywords) and len(sentence) < 80:
            factors.append(sentence)
        if len(factors) >= 4:
            break
    return factors
