"""Comparison tab: ranked table with AI bridge, overlay heatmap, GIF preview."""

import asyncio

from nicegui import ui

from src.evaluation.scoring import compute_composite_score, compute_space_score
from src.models.state import PatternScore, SessionState, effective_shake_amplitude
from src.patterns.registry import PatternRegistry
from src.simulation.camera import render_pattern_isoview
from src.simulation.scene_builder import build_pattern_scene
from src.simulation.scorer import compute_stability_score, run_physics
from src.visualization.comparison_table import render_gif_preview, render_ranked_table, render_summary_strip
from src.visualization.heatmap_colors import (
    HEATMAP_COLORS,
    displacement_to_color,
    dynamic_bucket_labels,
    estimate_max_displacement,
)
from src.visualization.scene_3d import PalletScene3D

__all__ = ["ComparisonPanel", "displacement_to_color"]


class ComparisonPanel:
    """Comparison tab: run all patterns, show ranked table + overlay."""

    def __init__(self, state: SessionState, gif_cache: dict | None = None) -> None:
        self.state = state
        self._gif_cache = gif_cache if gif_cache is not None else {}
        self._container: ui.column | None = None
        self._overlay_3d: PalletScene3D = PalletScene3D()
        self._status_label: ui.label | None = None
        self._spinner: ui.spinner | None = None
        self._table_container: ui.column | None = None
        self._pattern_select: ui.select | None = None
        self._empty_hint: ui.row | None = None
        self._heatmap_mode: str = "shake"
        self._thumbnails: dict[str, bytes] = {}
        self._gif_preview_container: ui.column | None = None
        self._compare_btn: ui.button | None = None
        self._cancel_btn: ui.button | None = None
        self._sort_key: str = "composite"
        self._comparison_task: asyncio.Task | None = None
        self._heatmap_legend: ui.label | None = None
        self._summary_container: ui.row | None = None
        self._overlay_card: ui.card | None = None

    def create(self, container: ui.column) -> None:
        """Build comparison tab UI inside the given container."""
        self._container = container
        with container:
            with ui.card().classes("w-full"):
                ui.label("Pattern Comparison").classes("text-h6")
                with ui.row().classes("items-center gap-4"):
                    self._compare_btn = ui.button(
                        "Compare All Patterns",
                        on_click=self._run_comparison,
                        icon="compare_arrows",
                    ).classes("bg-primary")
                    self._spinner = ui.spinner("dots", size="lg")
                    self._spinner.set_visibility(False)
                    self._cancel_btn = ui.button(
                        "Cancel", on_click=self._cancel_comparison, icon="cancel"
                    ).props("flat color=red")
                    self._cancel_btn.set_visibility(False)
                    self._status_label = ui.label("Ready").classes("text-body2")
                with ui.row().classes("items-center gap-2"):
                    ui.label("Sort by:").classes("text-caption text-grey")
                    for key, label in [
                        ("composite", "Composite"),
                        ("stability", "Stability"),
                        ("space", "Space"),
                    ]:
                        ui.button(
                            label,
                            on_click=lambda _, k=key: self._set_sort(k),
                        ).props("flat dense size=sm")

            with ui.row().classes("items-center gap-2 q-pa-md") as hint_row:
                ui.icon("info_outline", size="sm").classes("text-grey")
                ui.label("No scored patterns yet. Run Simulation or AI Recommend first.").classes(
                    "text-body2 text-grey"
                )
            self._empty_hint = hint_row

            self._summary_container = ui.row().classes("w-full items-center gap-4 q-pa-sm")
            self._summary_container.set_visibility(False)
            self._table_container = ui.column().classes("w-full")
            with ui.card().classes("w-full") as overlay_card:
                ui.label("Overlay Visualization").classes("text-h6")
                with ui.row().classes("items-center gap-4"):
                    ui.label("Select pattern:").classes("text-body2 text-grey")
                    self._pattern_select = ui.select(
                        label="Pattern",
                        options=[],
                        on_change=lambda e: self._render_overlay(e.value),
                    ).style("min-width: 200px")
                    ui.separator().props("vertical")
                    ui.label("Heatmap:").classes("text-body2 text-grey")
                    ui.radio(
                        ["shake", "tilt"],
                        value="shake",
                        on_change=lambda e: self._on_heatmap_mode(e.value),
                    ).props("inline dense")
                scene = self._overlay_3d.create(width=800, height=450)
                scene.style("width:800px; height:450px")
            self._overlay_card = overlay_card
            self._overlay_card.set_visibility(False)
            _default_buckets = dynamic_bucket_labels(4.0)
            with ui.row().classes("items-center gap-2 q-px-md").style(
                "background:#f5f5f5; border-radius:4px; padding:4px 12px"
            ) as legend_row:
                self._hm_label = ui.label("").classes("text-caption text-bold")
                self._bucket_labels: list[ui.label] = []
                for color, label in zip(HEATMAP_COLORS, _default_buckets):
                    swatch = "display:inline-block;width:14px;height:14px"
                    ui.html(f'<span style="{swatch};background:{color};border-radius:2px;'
                            f'vertical-align:middle"></span>').style("line-height:0")
                    lbl = ui.label(label).classes("text-caption")
                    self._bucket_labels.append(lbl)
            self._heatmap_legend = legend_row
            self._heatmap_legend.set_visibility(False)

            self._gif_preview_container = ui.column().classes("w-full")

    def _on_heatmap_mode(self, mode: str) -> None:
        self._heatmap_mode = mode
        if self._pattern_select and self._pattern_select.value:
            self._render_overlay(self._pattern_select.value)

    async def _run_comparison(self) -> None:
        """Score all patterns and display ranked table."""
        self._comparison_task = asyncio.current_task()
        self._spinner.set_visibility(True)
        self._cancel_btn.set_visibility(True)
        self._compare_btn.props("disable")
        self._status_label.set_text("Scoring all patterns...")
        self._empty_hint.set_visibility(False)
        self._table_container.clear()

        try:
            pattern_names = PatternRegistry.list_all()
            box = self.state.box
            pallet = self.state.get_pallet()

            effective_amp = effective_shake_amplitude(self.state.shake_amplitude_n, box)

            total = len(pattern_names)
            for i, name in enumerate(pattern_names, 1):
                self._status_label.set_text(f"Processing {i}/{total} ({name})...")
                pattern = PatternRegistry.get(name)
                result = pattern.generate(box, pallet, max_layers=self.state.max_layers)
                xml = build_pattern_scene(box, pallet, result)

                if name not in self._thumbnails:
                    thumb = await asyncio.to_thread(render_pattern_isoview, xml, 160, 120)
                    self._thumbnails[name] = thumb
                if name in self.state.scores:
                    continue
                box_names = [f"box_{j}" for j in range(result.total_boxes)]
                shake, tilt = await asyncio.to_thread(
                    run_physics,
                    xml,
                    box_names,
                    self.state.settle_s,
                    effective_amp,
                    self.state.tilt_angle_deg,
                )

                stability = compute_stability_score(shake, tilt, effective_amp)
                space = compute_space_score(result.utilization, result.num_layers)
                composite = compute_composite_score(stability, space)

                self.state.scores[name] = PatternScore(
                    pattern_name=name,
                    stability_score=stability,
                    space_score=space,
                    composite_score=composite,
                    shake_result=shake,
                    tilt_result=tilt,
                )

                await asyncio.sleep(0)  # yield for cancellation

            sorted_scores = self._get_sorted_scores()
            self._render_summary(sorted_scores)
            self._render_ranked_table(sorted_scores)
            self._update_overlay_selector(sorted_scores)

            self._status_label.set_text(f"Compared {len(pattern_names)} patterns")
        except Exception as e:
            self._status_label.set_text(f"Error: {e}")
            ui.notify(f"Comparison failed: {e}", type="negative")
        finally:
            self._spinner.set_visibility(False)
            self._cancel_btn.set_visibility(False)
            self._compare_btn.props(remove="disable")

    def _render_ranked_table(self, scores: list[PatternScore]) -> None:
        render_ranked_table(
            self._table_container, scores, self._thumbnails, on_row_click=self._on_row_click
        )

    def _render_summary(self, scores: list[PatternScore]) -> None:
        if self._summary_container and scores:
            render_summary_strip(self._summary_container, scores)

    def _get_sorted_scores(self) -> list[PatternScore]:
        key_map = {"composite": "composite_score", "stability": "stability_score", "space": "space_score"}
        attr = key_map.get(self._sort_key, "composite_score")
        return sorted(self.state.scores.values(), key=lambda s: getattr(s, attr), reverse=True)

    def _set_sort(self, key: str) -> None:
        self._sort_key = key
        if not self.state.scores:
            return
        sorted_scores = self._get_sorted_scores()
        self._render_summary(sorted_scores)
        self._render_ranked_table(sorted_scores)

    def _cancel_comparison(self) -> None:
        """Cancel running comparison."""
        if self._comparison_task and not self._comparison_task.done():
            self._comparison_task.cancel()
            self._status_label.set_text("Cancelled")
            ui.notify("Comparison cancelled", type="warning")

    def _on_row_click(self, pattern_name: str) -> None:
        """Handle table row click — update overlay to show selected pattern."""
        if self._pattern_select:
            self._pattern_select.value = pattern_name
        self._render_overlay(pattern_name)

    def _update_overlay_selector(self, sorted_scores: list[PatternScore]) -> None:
        scored_names = [s.pattern_name for s in sorted_scores]
        self._pattern_select.options = scored_names
        if scored_names:
            self._pattern_select.value = scored_names[0]
            self._render_overlay(scored_names[0])

    def _render_overlay(self, pattern_name: str | None) -> None:
        """Render displacement heatmap overlay using shake or tilt data."""
        if not pattern_name or pattern_name not in self.state.scores:
            return
        scene = self._overlay_3d.scene
        if scene is None:
            return
        if self._overlay_card:
            self._overlay_card.set_visibility(True)
            ui.run_javascript("setTimeout(() => window.dispatchEvent(new Event('resize')), 100)")

        score = self.state.scores[pattern_name]
        box = self.state.box
        effective_amp = effective_shake_amplitude(self.state.shake_amplitude_n, box)
        pallet = self.state.get_pallet()
        pattern = PatternRegistry.get(pattern_name)
        result = pattern.generate(box, pallet, max_layers=self.state.max_layers)

        # Select data source based on heatmap mode
        source = score.shake_result if self._heatmap_mode == "shake" else score.tilt_result
        per_box_disp: dict[str, float] = source.per_box_displacement_mm if source else {}
        disp_list = [per_box_disp.get(f"box_{i}", 0.0) for i in range(len(result.placements))]

        # Use observed displacement range for relative coloring within pattern
        if disp_list and max(disp_list) > 0:
            max_exp = max(disp_list) * 1.05  # 5% headroom above observed max
        else:
            max_exp = estimate_max_displacement(effective_amp, box.weight_kg)

        scene.clear()
        with scene:
            self._overlay_3d.render_pallet(pallet)
            self._overlay_3d.render_pattern(
                box, result, displacement_mm=disp_list, max_expected_mm=max_exp
            )

        if self._heatmap_legend:
            buckets = dynamic_bucket_labels(max_exp)
            self._hm_label.set_text(f"{self._heatmap_mode.title()} Disp:")
            for lbl, txt in zip(self._bucket_labels, buckets):
                lbl.set_text(txt)
            self._heatmap_legend.set_visibility(True)

        self._render_gif_preview(pattern_name)

    def _render_gif_preview(self, pattern_name: str) -> None:
        if self._gif_preview_container:
            render_gif_preview(self._gif_preview_container, self._gif_cache, pattern_name)

    def reset(self) -> None:
        """Reset comparison UI to empty state when scores are invalidated."""
        if self._summary_container is not None:
            self._summary_container.set_visibility(False)
        if self._table_container is not None:
            self._table_container.clear()
        self._thumbnails.clear()
        if self._empty_hint is not None:
            self._empty_hint.set_visibility(True)
        if self._pattern_select is not None:
            self._pattern_select.set_options([])
        if self._overlay_card is not None:
            self._overlay_card.set_visibility(False)
        if self._heatmap_legend:
            self._heatmap_legend.set_visibility(False)

    def set_renders(self, renders: dict[str, bytes]) -> None:
        """Receive renders from AI pipeline to use as thumbnails."""
        self._thumbnails.update(renders)

    def refresh(self) -> None:
        """Refresh comparison display with current state scores."""
        if not self.state.scores or self._empty_hint is None:
            return
        self._empty_hint.set_visibility(False)
        sorted_scores = self._get_sorted_scores()
        if self._table_container is not None:
            self._render_ranked_table(sorted_scores)
        if self._pattern_select is not None:
            self._update_overlay_selector(sorted_scores)
