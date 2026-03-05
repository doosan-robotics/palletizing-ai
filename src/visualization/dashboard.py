"""Dashboard components: score gauges, metrics cards, result panels."""

from nicegui import ui

from src.models.stability import StabilityResult
from src.models.state import PatternScore
from src.visualization.animation import SimulationReplay


def render_stability_card(result: StabilityResult) -> None:
    """Render a single stability test result as a NiceGUI card.

    Shows: test_type icon, max/mean displacement, max rotation,
    survived/toppled counts, duration. Red/green coloring.
    """
    icon_map = {"shake": "vibration", "tilt": "rotate_right"}
    color = "green" if result.toppled_count == 0 else "red"

    with ui.card().classes("w-full"):
        with ui.row().classes("items-center gap-2"):
            ui.icon(icon_map.get(result.test_type, "science")).classes(f"text-{color}")
            ui.label(f"{result.test_type.upper()} Test").classes("text-subtitle1 font-bold")

        with ui.grid(columns=3).classes("w-full gap-2"):
            ui.label(f"Max Disp: {result.max_displacement_mm:.2f} mm")
            ui.label(f"Mean Disp: {result.mean_displacement_mm:.2f} mm")
            ui.label(f"Max Rot: {result.max_rotation_deg:.2f}°")
            ui.label(f"Survived: {result.survived_count}/{result.total_boxes}")
            ui.label(f"Toppled: {result.toppled_count}")
            ui.label(f"Duration: {result.duration_s:.1f}s")

        if result.toppled_boxes:
            ui.label(f"Toppled: {', '.join(result.toppled_boxes)}").classes("text-red")


def score_color(score: float) -> str:
    """Return Quasar color name for a score value (4-tier: 80/60/40)."""
    if score >= 80:
        return "green"
    if score >= 60:
        return "blue"
    if score >= 40:
        return "orange"
    return "red"


def _score_label(score: float) -> str:
    """Return human-readable interpretation for a composite score value."""
    if score >= 80:
        return "Excellent"
    if score >= 60:
        return "Good"
    if score >= 40:
        return "Acceptable"
    return "Poor"


def _score_label_color(score: float) -> str:
    """Return Quasar color name matching the score interpretation tier."""
    if score >= 80:
        return "green"
    if score >= 60:
        return "blue"
    if score >= 40:
        return "orange"
    return "red"


def render_score_gauge(score: PatternScore) -> None:
    """Render composite score as a circular gauge + sub-scores.

    Shows: pattern_name, composite_score (0-100) as circular progress,
    interpretation label, stability_score bar, space_score bar.
    """
    with ui.card().classes("w-full q-pa-sm"):
        with ui.row().classes("items-center gap-2 no-wrap"):
            color = score_color(score.composite_score)
            ui.circular_progress(
                value=score.composite_score / 100,
                show_value=False,
                size="56px",
                color=color,
            ).props('font-size="0"')
            with ui.column().classes("gap-0"):
                ui.label(score.pattern_name).classes("text-subtitle1 text-bold")
                score_label = ui.label(f"{score.composite_score:.0f} / 100").classes(
                    f"text-h6 text-{color} q-ma-none"
                )
                if score.reasoning_score is not None:
                    score_label.tooltip("With AI: 40% Stability + 30% Space + 30% Reasoning")
                else:
                    score_label.tooltip("Without AI: 50% Stability + 50% Space")
                interp = _score_label(score.composite_score)
                interp_color = _score_label_color(score.composite_score)
                ui.label(interp).classes(f"text-caption text-{interp_color}")

        with ui.column().classes("w-full gap-0 q-mt-xs"):
            with ui.row().classes("items-center no-wrap"):
                ui.label("Stability").classes("text-caption")
                ui.space()
                ui.label(f"{score.stability_score:.0f}").classes("text-caption text-bold")
            ui.linear_progress(
                value=score.stability_score / 100, show_value=False, color="blue"
            ).classes("w-full")

            with ui.row().classes("items-center no-wrap"):
                ui.label("Space").classes("text-caption")
                ui.space()
                ui.label(f"{score.space_score:.0f}").classes("text-caption text-bold")
            ui.linear_progress(
                value=score.space_score / 100, show_value=False, color="purple"
            ).classes("w-full")


def render_score_breakdown(
    score: PatternScore,
    penalty_detail: dict,
    utilization: float,
    num_layers: int,
) -> None:
    """Render collapsible score breakdown with penalty details.

    Shows stability penalties, space calculation, and composite formula.
    """
    with ui.expansion("Score Breakdown", icon="analytics").classes("w-full"):
        # Stability breakdown
        ui.label("Stability Score").classes("text-subtitle2 text-bold")
        stab = penalty_detail.get("stability_score", 0)
        ui.label(
            f"  Base: 100.0 − {penalty_detail.get('total_penalty', 0):.1f} penalty = {stab:.1f}"
        )

        for test_name in ["shake", "tilt"]:
            detail = penalty_detail.get(test_name, {})
            if not detail:
                continue
            with ui.card().classes("w-full q-pa-sm q-my-xs"):
                ui.label(f"{test_name.upper()} Test Penalties").classes("text-caption text-bold")
                with ui.grid(columns=2).classes("w-full gap-1"):
                    toppled = detail.get("toppled_count", 0)
                    if toppled > 0:
                        ui.label(f"Toppled: {toppled} boxes").classes("text-red")
                        ui.label(f"−{detail.get('topple_penalty', 0):.1f}").classes("text-red")

                    disp = detail.get("displacement_mm", 0)
                    disp_excess = detail.get("displacement_excess_mm", 0)
                    if disp_excess > 0:
                        ui.label(f"Displacement: {disp:.1f}mm (>{2.0}mm)")
                        ui.label(f"−{detail.get('displacement_penalty', 0):.1f}")

                    rot = detail.get("rotation_deg", 0)
                    rot_excess = detail.get("rotation_excess_deg", 0)
                    if rot_excess > 0:
                        ui.label(f"Rotation: {rot:.1f}° (>{5.0}°)")
                        ui.label(f"−{detail.get('rotation_penalty', 0):.1f}")

                    total_p = detail.get("total_penalty", 0)
                    if total_p == 0:
                        ui.label("No penalties").classes("text-green")
                        ui.label("0.0").classes("text-green")

        ui.separator()

        # Space breakdown
        ui.label("Space Score").classes("text-subtitle2 text-bold")
        height_bonus = min(10.0, num_layers * 2.0)
        space_raw = utilization * 100
        ui.label(
            f"  Utilization: {utilization:.0%} ({space_raw:.1f}) + Height bonus: {height_bonus:.1f}"
        )
        ui.label(f"  = {min(100.0, space_raw + height_bonus):.1f}")

        ui.separator()

        # Composite formula
        ui.label("Composite Score").classes("text-subtitle2 text-bold")
        if score.reasoning_score is not None:
            ui.label(
                f"  0.4 × {score.stability_score:.1f} + 0.3 × {score.space_score:.1f}"
                f" + 0.3 × {score.reasoning_score:.1f} = {score.composite_score:.1f}"
            )
        else:
            ui.label(
                f"  0.5 × {score.stability_score:.1f} + 0.5 × {score.space_score:.1f}"
                f" = {score.composite_score:.1f}"
            )


def render_sim_results(
    score: PatternScore,
    shake: StabilityResult,
    tilt: StabilityResult,
    penalty_detail: dict,
    utilization: float,
    num_layers: int,
) -> None:
    """Render compact simulation results: gauge + 1-line summaries + expandable details."""
    render_score_gauge(score)
    all_ok = shake.toppled_count == 0 and tilt.toppled_count == 0
    total_toppled = shake.toppled_count + tilt.toppled_count
    if all_ok:
        ui.chip("ALL STABLE", icon="verified", color="positive").classes(
            "w-full justify-center"
        ).props("outline")
    else:
        ui.chip(
            f"{total_toppled} TOPPLE{'S' if total_toppled > 1 else ''}",
            icon="warning",
            color="negative",
        ).classes("w-full justify-center")
    for r in [shake, tilt]:
        ok = r.toppled_count == 0
        with ui.row().classes("items-center gap-2 w-full no-wrap"):
            ui.chip(
                f"{r.test_type.upper()} {'STABLE' if ok else 'TOPPLED'}",
                icon="check_circle" if ok else "error",
                color="green" if ok else "red",
            ).props("dense outline" if ok else "dense")
            ui.label(f"{r.max_displacement_mm:.1f}mm · {r.survived_count}/{r.total_boxes}").classes(
                "text-caption text-grey-7"
            )
    # Interpretation sentence
    if shake.toppled_count > 0 or tilt.toppled_count > 0:
        failed_test = "shake" if shake.toppled_count > 0 else "tilt"
        ui.label(f"⚠ Not recommended — boxes toppled under {failed_test} test").classes(
            "text-caption text-red q-mt-xs"
        )
    elif score.composite_score < 60:
        ui.label("△ Marginal stability — consider a different pattern").classes(
            "text-caption text-orange q-mt-xs"
        )
    else:
        ui.label("✓ Ready for deployment — stable under vibration and tilt").classes(
            "text-caption text-green q-mt-xs"
        )

    with ui.expansion("Details", icon="info").classes("w-full"):
        for r in [shake, tilt]:
            render_stability_card(r)
        render_score_breakdown(score, penalty_detail, utilization, num_layers)


def render_results_summary(scores: list[PatternScore]) -> None:
    """Render ranked summary table of all scored patterns.

    Columns: Rank, Pattern, Composite, Stability, Space, AI Rank, Status.
    Sorted by composite_score descending.
    """
    if not scores:
        ui.label("No results yet.").classes("text-body2 text-grey")
        return

    has_ai = any(s.ai_rank is not None for s in scores)

    columns = [
        {"name": "rank", "label": "#", "field": "rank", "align": "center"},
        {"name": "pattern", "label": "Pattern", "field": "pattern", "align": "left"},
        {"name": "composite", "label": "Composite", "field": "composite", "align": "center"},
        {"name": "stability", "label": "Stability", "field": "stability", "align": "center"},
        {"name": "space", "label": "Space", "field": "space", "align": "center"},
    ]
    if has_ai:
        columns.append(
            {"name": "ai_rank", "label": "AI Rank", "field": "ai_rank", "align": "center"}
        )
    columns.append({"name": "status", "label": "Status", "field": "status", "align": "center"})

    rows = []
    for i, s in enumerate(scores, 1):
        has_topple = any(
            r is not None and r.toppled_count > 0 for r in [s.shake_result, s.tilt_result]
        )
        row = {
            "rank": i,
            "pattern": s.pattern_name,
            "composite": f"{s.composite_score:.0f}",
            "stability": f"{s.stability_score:.0f}",
            "space": f"{s.space_score:.0f}",
            "status": "⚠ Topple" if has_topple else "✓ Stable",
        }
        if has_ai:
            row["ai_rank"] = f"#{s.ai_rank}" if s.ai_rank else "—"
        rows.append(row)

    ui.table(columns=columns, rows=rows, row_key="rank").classes("w-full")


def render_replay_inline(shake_gif: bytes, tilt_gif: bytes) -> None:
    """Render inline GIF replay widget below simulation results."""
    replay = SimulationReplay()
    replay.build(shake_gif, tilt_gif)
