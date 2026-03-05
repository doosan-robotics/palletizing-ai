"""AI Analysis tab: pipeline stepper, VLM input section, test visualization, GIF replay."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from nicegui import ui

from src.models.state import PipelineStatus, SessionState
from src.pipeline.runner import PipelineRunner
from src.visualization.ai_insight import build_ai_insights
from src.visualization.ai_tab_renders import (
    friendly_error as _friendly_error,
    record_gif_replay,
    render_vlm_input_section,
    run_danger_analysis,
)
from src.visualization.ai_tab_tournament import (
    render_round_stepper,
    render_tournament_round_cards,
)
from src.visualization.ai_tab_widgets import (
    extract_key_factors,
    render_ai_override_badge,
    render_ai_recommendation_header,
    render_debug_panel,
    render_timing_card,
)
from src.visualization.dashboard import render_results_summary, render_score_gauge
from src.visualization.test_explainer import build_combined as build_test_explanation


class AITab:
    """AI Analysis tab: tournament pipeline UI, VLM input, insights, GIF replay."""

    def __init__(self, state: SessionState, gif_cache: dict | None = None) -> None:
        self.state = state
        self._recommender = None
        self._gif_cache = gif_cache if gif_cache is not None else {}
        self._pipeline_task: asyncio.Task | None = None
        # UI widgets (populated in build())
        self._ai_btn: ui.button | None = None
        self._cancel_btn: ui.button | None = None
        self._ai_spinner: ui.spinner | None = None
        self._ai_status: ui.label | None = None
        self._ai_log: ui.log | None = None
        self._backend_label: ui.label | None = None
        self._stage_container: ui.row | None = None
        self._log_expansion: ui.expansion | None = None
        # Result section containers
        self._ai_recommendation_container: ui.column | None = None
        self._vlm_input_container: ui.column | None = None
        self._ai_insight_container: ui.column | None = None
        self._gif_container: ui.column | None = None
        self._danger_container: ui.column | None = None
        self._render_gallery_container: ui.column | None = None
        self._ai_result_container: ui.column | None = None
        self._test_explain_container: ui.column | None = None
        self._round_results_container: ui.column | None = None
        self._ai_debug_container: ui.column | None = None
        self._completed_rounds: set[str] = set()
        self._active_round: str | None = None
        self.on_pipeline_complete: Callable[[dict[str, bytes] | None], None] | None = None

    def build(self) -> None:
        """Build the AI Analysis tab UI layout."""
        with ui.card().classes("w-full"):
            ui.label("AI Analysis").classes("text-h6")
            with ui.row().classes("items-center gap-4"):
                self._ai_btn = ui.button(
                    "AI Recommend",
                    on_click=self.run_pipeline,
                    icon="auto_awesome",
                ).classes("bg-deep-purple")
                self._cancel_btn = ui.button(
                    "Cancel", on_click=self._cancel_pipeline, icon="cancel"
                ).props("flat color=red")
                self._cancel_btn.set_visibility(False)
                self._ai_spinner = ui.spinner("dots", size="lg")
                self._ai_spinner.set_visibility(False)
                self._ai_status = ui.label("Ready").classes("text-body2")
            self._backend_label = ui.label("").classes("text-caption text-grey-7")
        self._stage_container = ui.row().classes("w-full gap-3 q-mt-sm")
        self._stage_container.set_visibility(False)
        with ui.expansion("Progress Log", icon="terminal").classes("w-full") as self._log_expansion:
            self._ai_log = ui.log(max_lines=50).classes("w-full h-40")

        # Group 1: Summary
        with ui.expansion("Summary", icon="summarize", value=True).classes("w-full"):
            self._ai_recommendation_container = ui.column().classes("w-full gap-2")
            self._ai_insight_container = ui.column().classes("w-full gap-2")
            self._round_results_container = ui.column().classes("w-full gap-2")
            self._ai_result_container = ui.column().classes("w-full gap-2")

        # Group 2: Details
        with ui.expansion("Details", icon="info").classes("w-full"):
            self._vlm_input_container = ui.column().classes("w-full gap-2")
            self._gif_container = ui.column().classes("w-full gap-2")
            self._danger_container = ui.column().classes("w-full gap-2")
            self._render_gallery_container = ui.column().classes("w-full gap-2")
            self._test_explain_container = ui.column().classes("w-full gap-2 q-mt-md")
            build_test_explanation(self._test_explain_container, self.state)

        # Group 3: Debug
        with ui.expansion("Debug", icon="bug_report").classes("w-full"):
            self._ai_debug_container = ui.column().classes("w-full")

    def _cancel_pipeline(self) -> None:
        """Cancel running AI pipeline."""
        if self._pipeline_task and not self._pipeline_task.done():
            self._pipeline_task.cancel()
            if self._ai_status:
                self._ai_status.set_text("Cancelled")
            ui.notify("Pipeline cancelled", type="warning")
        if self._cancel_btn:
            self._cancel_btn.set_visibility(False)

    def _update_round_stepper(
        self,
        active_round: str | None,
        completed: set[str],
        substep: str = "",
    ) -> None:
        """Refresh the round stepper display."""
        self._active_round = active_round
        self._completed_rounds = completed
        self._stage_container.set_visibility(True)
        render_round_stepper(self._stage_container, active_round, completed, substep)

    def _clear_all_containers(self) -> None:
        """Reset all result containers for a fresh pipeline run."""
        for c in (
            self._ai_result_container,
            self._round_results_container,
            self._ai_debug_container,
            self._gif_container,
            self._ai_insight_container,
            self._render_gallery_container,
            self._danger_container,
            self._vlm_input_container,
            self._ai_recommendation_container,
        ):
            c.clear()

    async def run_pipeline(self) -> None:
        """Run the tournament AI pipeline with round stepper."""
        self._pipeline_task = asyncio.current_task()
        if self._cancel_btn:
            self._cancel_btn.set_visibility(True)
        self._ai_spinner.set_visibility(True)
        self._ai_btn.props("disable")
        self._ai_status.set_text("Loading AI model...")
        self._clear_all_containers()
        self._log_expansion.set_value(True)
        self._ai_log.clear()

        completed_rounds: set[str] = set()
        self._update_round_stepper(None, completed_rounds)

        def on_progress(stage: str, message: str) -> None:
            self._ai_log.push(f"[{stage.upper()}] {message}")
            self._ai_status.set_text(message)
            if stage.startswith("round"):
                round_num = int(stage[-1])
                for i in range(1, round_num):
                    completed_rounds.add(f"round{i}")
                self._update_round_stepper(stage, completed_rounds, "SIMULATE")
            elif stage == "tune":
                self._update_round_stepper(self._active_round, completed_rounds, "TUNE")
            elif stage == "explain":
                completed_rounds.update({"round1", "round2", "round3"})
                self._update_round_stepper("explain", completed_rounds)
            elif stage == "generate":
                self._update_round_stepper(None, completed_rounds, "GENERATE")
            elif stage in {"simulate", "select"}:
                self._update_round_stepper(self._active_round, completed_rounds, stage.upper())

        try:
            await self._maybe_load_recommender()
            runner = PipelineRunner(
                self.state, recommender=self._recommender, on_progress=on_progress
            )
            scores = await runner.run()
            completed_rounds.update({"round1", "round2", "round3", "explain"})
            self._update_round_stepper(None, completed_rounds)
            self.state.select_prompt = runner.select_prompt
            self.state.select_response = runner.select_response
            self.state.explain_prompt = runner.explain_prompt
            self.state.explain_response = runner.explain_response
            sorted_scores = sorted(scores.values(), key=lambda s: s.composite_score, reverse=True)
            best_name = self.state.ai_recommendation
            explanation = self.state.ai_explanation or ""

            render_ai_recommendation_header(
                self._ai_recommendation_container, best_name, explanation
            )
            if runner.pattern_renders:
                render_vlm_input_section(
                    self._vlm_input_container, runner.pattern_renders, scores, best_name
                )

            key_factors = extract_key_factors(explanation)
            with self._ai_insight_container:
                override_box = ui.column().classes("w-full")
                if best_name:
                    best_score = next(
                        (s for s in sorted_scores if s.pattern_name == best_name), None
                    )
                    ai_reasoning = best_score.ai_reasoning if best_score else ""
                    render_ai_override_badge(override_box, best_name, sorted_scores, ai_reasoning)
                build_ai_insights(
                    self._ai_insight_container,
                    sorted_scores,
                    best_name or (sorted_scores[0].pattern_name if sorted_scores else ""),
                    explanation,
                    key_factors,
                )

            _bg = asyncio.create_task
            _bg(
                record_gif_replay(
                    self.state,
                    runner,
                    best_name,
                    self._gif_cache,
                    self._gif_container,
                    self._ai_log,
                    self._ai_status,
                )
            )
            _bg(
                run_danger_analysis(
                    self.state,
                    runner,
                    scores,
                    sorted_scores,
                    best_name,
                    self._danger_container,
                    self._ai_log,
                    self._ai_status,
                )
            )

            render_tournament_round_cards(
                self._round_results_container,
                self.state.tournament_rounds,
            )
            render_timing_card(
                self._ai_result_container,
                self.state.pipeline_timings or {},
            )
            with self._ai_result_container:
                if sorted_scores:
                    render_score_gauge(sorted_scores[0])
                    ui.label("Pattern Rankings").classes("text-h6 q-mt-md")
                    render_results_summary(sorted_scores)
            render_debug_panel(
                self._ai_debug_container,
                runner.select_prompt,
                runner.select_response,
                runner.explain_prompt,
                runner.explain_response,
                self.state.ai_recommendation,
            )

            # Collapse log so recommendation banner is visible
            self._log_expansion.set_value(False)
            self._stage_container.set_visibility(False)

            if self.on_pipeline_complete is not None:
                self.on_pipeline_complete(runner.pattern_renders or None)

            n = len(scores)
            self._ai_status.set_text(f"Complete: {n} patterns")
            ui.notify("AI Pipeline complete!", type="positive")
        except Exception as e:
            self.state.status = PipelineStatus.ERROR
            error_msg = _friendly_error(e)
            self._ai_status.set_text(f"Error: {error_msg}")
            self._ai_log.push(f"[ERROR] {e}")
            ui.notify(f"Pipeline failed: {error_msg}", type="negative")
        finally:
            self._ai_spinner.set_visibility(False)
            self._ai_btn.props(remove="disable")
            if self._cancel_btn:
                self._cancel_btn.set_visibility(False)

    async def _maybe_load_recommender(self) -> None:
        """Lazy-load the Recommender with an elapsed-time ticker."""
        if self._recommender is not None:
            return
        import time
        from src.reasoning.recommender import Recommender

        self._ai_log.push("[INIT] Loading AI model...")
        start = time.monotonic()
        _loading = True

        async def _tick() -> None:
            while _loading:
                self._ai_status.set_text(f"Loading AI model... ({int(time.monotonic() - start)}s)")
                await asyncio.sleep(1)

        task = asyncio.create_task(_tick())
        try:
            self._recommender = await asyncio.to_thread(Recommender)
        finally:
            _loading = False
            task.cancel()
        name = self._recommender.backend_display_name
        self._ai_log.push(f"[INIT] Model loaded — Backend: {name}")
        self._ai_status.set_text(f"Ready \u2014 {name}")
        if self._backend_label is not None:
            self._backend_label.set_text(f"Model: {name}")
