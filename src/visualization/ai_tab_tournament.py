"""Tournament round widgets for the AI Analysis tab: stepper and result cards."""

from __future__ import annotations

import statistics

from nicegui import ui

from src.reasoning.tune_prompts import direction_signal


def _delta_arrow(new: float, old: float) -> str:
    """Return arrow indicator for parameter change direction."""
    if new > old + 0.01:
        return f"\u2191{new - old:+.0f}"
    elif new < old - 0.01:
        return f"\u2193{new - old:+.0f}"
    return "="


def _params_with_delta(params, prev_params, freq_text: str) -> str:
    """Build params text with delta arrows compared to previous round."""
    shake = f"shake={params.shake_amplitude_n:.0f}N"
    tilt = f"tilt={params.tilt_angle_deg:.0f}\u00b0 ({params.tilt_axis})"

    if prev_params is not None:
        s_delta = _delta_arrow(params.shake_amplitude_n, prev_params.shake_amplitude_n)
        t_delta = _delta_arrow(params.tilt_angle_deg, prev_params.tilt_angle_deg)
        axis_change = (
            f" {prev_params.tilt_axis}\u2192{params.tilt_axis}"
            if params.tilt_axis != prev_params.tilt_axis
            else ""
        )
        shake = f"shake={params.shake_amplitude_n:.0f}N({s_delta})"
        tilt = f"tilt={params.tilt_angle_deg:.0f}\u00b0({t_delta}){axis_change}"

    return f"{shake}, {tilt}, freq=[{freq_text}]"


# Tournament round stage definitions: (key, label, icon, subtitle_template)
ROUND_STAGES = [
    ("round1", "ROUND 1", "filter_1", "10 → 5"),
    ("round2", "ROUND 2", "filter_2", "5 → 2"),
    ("round3", "ROUND 3", "filter_3", "2 → 1"),
    ("explain", "EXPLAIN", "chat", "Final"),
]


def render_round_stepper(
    container: ui.row,
    active_round: str | None,
    completed_rounds: set[str],
    substep: str = "",
) -> None:
    """Render 2-level tournament stepper.

    Args:
        container: NiceGUI row to clear and repopulate.
        active_round: Currently running round key (e.g. "round2").
        completed_rounds: Set of completed round keys.
        substep: Current substep text (e.g. "SIMULATE", "TUNE", "CUT").
    """
    container.clear()
    with container:
        with ui.row().classes("items-stretch gap-3 w-full justify-center q-py-sm"):
            for key, label, icon, subtitle in ROUND_STAGES:
                is_done = key in completed_rounds
                is_active = key == active_round
                if is_done:
                    card_style = "border:2px solid #4caf50; background:#e8f5e9;"
                    icon_color = "green"
                    text_class = "text-green"
                elif is_active:
                    card_style = "border:2px solid #7c4dff; background:#ede7f6;"
                    icon_color = "deep-purple"
                    text_class = "text-deep-purple"
                else:
                    card_style = "border:2px solid #bdbdbd; background:#fafafa;"
                    icon_color = "grey"
                    text_class = "text-grey-6"

                with (
                    ui.card()
                    .classes("items-center q-pa-sm")
                    .style(f"min-width:120px; {card_style}")
                ):
                    with ui.column().classes("items-center gap-1"):
                        ui.icon(icon, color=icon_color).classes("text-xl")
                        ui.label(label).classes(f"text-caption text-bold {text_class}")
                        ui.label(subtitle).classes("text-caption text-grey-6")
                        if is_done:
                            ui.icon("check_circle", color="green").classes("text-sm")
                        elif is_active:
                            with ui.row().classes("items-center gap-1"):
                                ui.spinner("dots", size="sm", color="deep-purple")
                                if substep:
                                    ui.label(substep).classes("text-caption text-deep-purple")
                        else:
                            ui.label("").style("height:16px;")


def render_round_result_card(
    container,
    round_number: int,
    survivors: list[tuple[str, float, float, float]],
    eliminated: list[tuple[str, float, float, float]],
    params_text: str = "",
    tune_reasoning: str = "",
    ai_input_text: str = "",
) -> None:
    """Render a round result card showing survivors and eliminated patterns.

    Args:
        container: NiceGUI container to append to.
        round_number: Round number (1, 2, 3).
        survivors: List of (name, composite, stability, space) tuples for survivors.
        eliminated: List of (name, composite, stability, space) tuples for eliminated.
        params_text: Text describing simulation parameters used.
        tune_reasoning: VLM reasoning for parameter choice (rounds 2+).
        ai_input_text: AI input metrics for this round (stdev, avg, direction signal).
    """
    total_in = len(survivors) + len(eliminated)
    with container:
        with ui.card().classes("w-full q-pa-sm").style("border-left:4px solid #7c4dff;"):
            with ui.row().classes("items-center gap-2 q-mb-xs"):
                ui.icon("emoji_events", color="deep-purple").classes("text-lg")
                ui.label(f"Round {round_number} ({total_in} → {len(survivors)})").classes(
                    "text-subtitle2 text-bold"
                )
                if params_text:
                    ui.label(params_text).classes("text-caption text-grey-7")

            if ai_input_text:
                ui.label(ai_input_text).classes("text-caption text-blue-7 q-mb-xs")

            with ui.row().classes("flex-wrap gap-2"):
                for name, score, stab, space in survivors:
                    ui.chip(
                        f"{name}: {score:.0f} (S:{stab:.0f} U:{space:.0f})",
                        icon="check_circle",
                        color="green",
                    ).props("dense outline")
                for name, score, stab, space in eliminated:
                    ui.chip(
                        f"{name}: {score:.0f} (S:{stab:.0f} U:{space:.0f})",
                        icon="cancel",
                        color="red",
                    ).props("dense outline").classes("line-through")

            if tune_reasoning:
                ui.label(tune_reasoning).classes("text-caption text-grey-7 q-mt-xs")


def render_tournament_round_cards(
    container,
    tournament_rounds: list,
) -> None:
    """Render result cards for all tournament rounds into container.

    Args:
        container: NiceGUI container to append cards to.
        tournament_rounds: List of TournamentRound from SessionState.
    """
    if not tournament_rounds:
        return
    prev_params = None
    with container:
        for tr in tournament_rounds:
            survivors = [
                (s.pattern_name, s.composite_score, s.stability_score, s.space_score)
                for s in tr.scores
                if s.pattern_name in tr.survivors
            ]
            eliminated = [
                (s.pattern_name, s.composite_score, s.stability_score, s.space_score)
                for s in tr.scores
                if s.pattern_name in tr.eliminated
            ]
            freq_parts = [
                f"R{i + 1}({r.freq_x_hz:.0f}/{r.freq_y_hz:.0f}Hz)"
                for i, r in enumerate(tr.params.shake_rounds)
            ]
            freq_text = ", ".join(freq_parts) if freq_parts else "default"
            params_text = _params_with_delta(tr.params, prev_params, freq_text)
            prev_params = tr.params

            # AI input metrics (R2+ only — R1 has no tuning input)
            ai_input_text = ""
            if tr.round_number > 1 and len(tr.scores) >= 2:
                composites = [s.composite_score for s in tr.scores]
                avg = statistics.mean(composites)
                stdev = statistics.stdev(composites)
                signal = direction_signal(avg, stdev)
                signal_label = signal.split("(")[0].strip()
                ai_input_text = f"\U0001f4ca stdev={stdev:.1f} | avg={avg:.1f} | {signal_label}"  # pragma: no cover

            render_round_result_card(
                container,
                tr.round_number,
                survivors,
                eliminated,
                params_text,
                tr.tune_reasoning,
                ai_input_text,
            )
