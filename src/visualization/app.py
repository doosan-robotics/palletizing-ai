"""Main NiceGUI dashboard: 3D View, AI Analysis, and Comparison tabs."""

from nicegui import ui

# Import patterns to trigger registration
import src.patterns  # noqa: F401

from src.models.state import PipelineStatus, SessionState
from src.patterns.registry import PatternRegistry
from src.visualization.ai_tab import AITab
from src.visualization.comparison import ComparisonPanel
from src.visualization.settings_panel import update_box, update_cog
from src.visualization.view_tab import ViewTab
from src.visualization.sim_actions import restore_cached_results, run_simulation


class DashboardApp:
    """Main dashboard application managing tabs and shared state."""

    def __init__(self) -> None:
        self.state = SessionState()
        self._gif_cache: dict[str, tuple[bytes, bytes]] = {}
        self._recording_task_holder: list = [None]  # Mutable holder for background task
        self._sim_generation: int = 0
        self._generation_ref: list[int] = [0]
        self._pattern_names: list[str] = PatternRegistry.list_all()
        default = "Column Stack" if "Column Stack" in self._pattern_names else ""
        self.state.selected_pattern = default or next(iter(self._pattern_names), "")
        self._view_tab: ViewTab | None = None

    def create(self) -> None:
        """Build the full dashboard UI."""
        ui.query(".nicegui-content").style(
            "display: flex; flex-direction: column; height: 100vh; "
            "padding: 8px; overflow: hidden; box-sizing: border-box"
        )
        ui.label("Palletizing AI Dashboard").classes("text-h5 q-mb-none")

        with ui.tabs().classes("w-full") as tabs:
            view_tab = ui.tab("3D View", icon="view_in_ar")
            ai_tab = ui.tab("AI Analysis", icon="auto_awesome")
            compare_tab = ui.tab("Comparison", icon="compare")
        self._tabs = tabs
        self._ai_tab_ref = ai_tab

        with (
            ui.tab_panels(tabs, value=view_tab, on_change=self._on_tab_change)
            .classes("w-full q-pa-none")
            .style("flex: 1; min-height: 0; overflow: hidden")
        ) as tab_panels:
            self._tab_panels = tab_panels
            with ui.tab_panel(view_tab).classes("q-pa-sm").style("height: 100%"):
                self._view_tab = ViewTab(
                    state=self.state,
                    pattern_names=self._pattern_names,
                    on_pattern_change=self._on_pattern_change,
                    on_pallet_change=self._on_pallet_change,
                    on_box_change=self._on_box_change,
                    on_cog_change=self._on_cog_change,
                    on_layers_change=self._on_layers_change,
                    on_sim_change=self._on_sim_change,
                    on_run_simulation=self._run_simulation,
                    on_run_all_with_ai=self._run_all_with_ai,
                    on_update_3d_view=self._update_3d_view,
                    on_apply=self._on_apply_box_changes,
                )
                self._view_tab.build()
            with ui.tab_panel(ai_tab).style("height:100%; overflow-y:auto"):
                self._ai_tab = AITab(self.state, gif_cache=self._gif_cache)
                self._ai_tab.on_pipeline_complete = self._on_pipeline_complete
                self._ai_tab.build()
            with ui.tab_panel(compare_tab).style("height:100%; overflow-y:auto"):
                self._comparison_panel = ComparisonPanel(self.state, gif_cache=self._gif_cache)
                self._comparison_panel.create(ui.column().classes("w-full"))

    def _on_tab_change(self, e=None) -> None:
        """Fire resize so Three.js canvas re-renders after tab switch."""
        ui.run_javascript('setTimeout(() => window.dispatchEvent(new Event("resize")), 100)')

    async def _run_simulation(self) -> None:
        """Run shake/tilt tests on selected pattern with step-by-step progress."""
        recording = self._recording_task_holder[0]
        if recording and not recording.done():
            recording.cancel()
        self._sim_generation += 1
        self._generation_ref[0] = self._sim_generation
        comparison = getattr(self, "_comparison_panel", None)
        await run_simulation(
            self.state,
            self._view_tab,
            self._gif_cache,
            self._sim_generation,
            self._generation_ref,
            self._recording_task_holder,
            comparison,
        )

    def _on_pattern_change(self, name: str) -> None:
        self.state.selected_pattern = name
        self._sim_generation += 1
        self._generation_ref[0] = self._sim_generation
        self._view_tab.scene_3d.clear_selection()
        restore_cached_results(name, self.state, self._view_tab, self._gif_cache)
        self._update_3d_view()

    def _on_pallet_change(self, preset: str) -> None:
        self.state.pallet_preset = preset
        self._invalidate_scores()
        self._view_tab.scene_3d.clear_selection()
        self._update_3d_view()

    async def _run_all_with_ai(self) -> None:
        """One-click full pipeline: simulate selected pattern, then run AI pipeline."""
        await self._run_simulation()
        if self.state.status != PipelineStatus.COMPLETE:
            return
        self._tab_panels.set_value(self._ai_tab_ref)
        await self._ai_tab.run_pipeline()

    def _on_pipeline_complete(self, renders: dict[str, bytes] | None = None) -> None:
        if hasattr(self, "_tab_panels"):
            self._tab_panels.set_value(self._ai_tab_ref)
        if hasattr(self, "_comparison_panel"):
            if renders:
                self._comparison_panel.set_renders(renders)
            self._comparison_panel.refresh()

    def _invalidate_scores(self) -> None:
        """Clear stale scores and AI results when parameters change."""
        if self.state.scores:
            self.state.scores.clear()
            self._gif_cache.clear()
            self.state.pattern_results.clear()
            self.state.ai_recommendation = ""
            self.state.ai_explanation = ""
            self._sim_generation += 1
            self._generation_ref[0] = self._sim_generation
            vt = self._view_tab
            if vt:
                vt.sim_container.clear()
                vt.sim_status.set_text("Ready")
            ui.notify("Parameters changed — scores invalidated", type="warning")
            if hasattr(self, "_comparison_panel"):
                self._comparison_panel.reset()

    def _on_box_change(self, field: str, value: float) -> None:
        update_box(self.state, field, value)
        self._update_3d_view()

    def _on_cog_change(self, axis: int, value: float) -> None:
        update_cog(self.state, axis, value)

    def _on_apply_box_changes(self) -> None:
        """Invalidate scores when user explicitly clicks Apply Changes."""
        self._invalidate_scores()
        self._update_3d_view()

    def _on_sim_change(self) -> None:
        self._invalidate_scores()
        self._update_3d_view()

    def _on_layers_change(self, value: int) -> None:
        if value is not None and value > 0:
            self.state.max_layers = value
            self._invalidate_scores()

    def _update_3d_view(self) -> None:
        """Regenerate pattern and re-render 3D scene."""
        vt = self._view_tab
        if vt is None:
            return
        scene_3d = vt.scene_3d
        if not self.state.selected_pattern or scene_3d is None or scene_3d.scene is None:
            return
        try:
            pallet = self.state.get_pallet()
            pattern = PatternRegistry.get(self.state.selected_pattern)
            result = pattern.generate(self.state.box, pallet, max_layers=self.state.max_layers)
            scene_3d.scene.clear()
            scene_3d.render_pallet(pallet)
            scene_3d.render_pallet_edges(pallet)
            scene_3d.render_pattern(self.state.box, result, scene_3d.selected_box_index)
            if vt.info_hud:
                vt.info_hud.update(
                    result.pattern_name, result.total_boxes, result.num_layers, result.utilization
                )
                cached = self.state.scores.get(self.state.selected_pattern)
                if cached:
                    vt.info_hud.update_score(cached.composite_score)
                else:
                    vt.info_hud.clear_score()
            if vt.layer_legend:
                vt.layer_legend.update(result.num_layers)
            pallet_m = pallet.to_meters()
            stack_h = pallet_m[2] + result.num_layers * self.state.box.to_meters()[2]
            scene_3d.zoom_to_fit(pallet_m[0], pallet_m[1], stack_h, duration=0.3)
            if vt.viewport_toolbar:
                vt.viewport_toolbar.update_fit_params(pallet_m[0], pallet_m[1], stack_h)
        except Exception as e:
            ui.notify(
                f"Cannot generate: {e} — try a different pattern or box size",
                type="warning",
            )
