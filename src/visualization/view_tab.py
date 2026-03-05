"""3D View tab builder: top bar, toggleable settings panel, 3D viewport, and results panel."""

from nicegui import ui

from src.models.state import SessionState
from src.visualization.scene_3d import PalletScene3D
from src.visualization.settings_panel import build_controls_panel
from src.visualization.layer_legend import LayerLegend
from src.visualization.viewport_toolbar import (
    InfoHUD,
    ViewportToolbar,
    handle_box_click,
    setup_keyboard_shortcuts,
)

_SETTINGS_ON = (
    "width: 280px; min-width: 280px; border-right: 1px solid #d0d0d0; "
    "padding: 8px; overflow-y: auto; opacity: 1; transition: all 0.3s ease; "
    "background: #fafafa; box-shadow: 2px 0 8px rgba(0,0,0,0.08)"
)
_SETTINGS_OFF = (
    "width: 0; min-width: 0; padding: 0; border: none; "
    "overflow: hidden; opacity: 0; transition: all 0.3s ease"
)


class ViewTab:
    """Builds and owns the 3D View tab UI."""

    def __init__(
        self,
        state: SessionState,
        pattern_names: list[str],
        on_pattern_change,
        on_pallet_change,
        on_box_change,
        on_cog_change,
        on_layers_change,
        on_sim_change,
        on_run_simulation,
        on_run_all_with_ai,
        on_update_3d_view,
        on_apply: object = None,
    ) -> None:
        self._state = state
        self._pattern_names = pattern_names
        self._on_pattern_change = on_pattern_change
        self._on_pallet_change = on_pallet_change
        self._on_box_change = on_box_change
        self._on_cog_change = on_cog_change
        self._on_layers_change = on_layers_change
        self._on_sim_change = on_sim_change
        self._on_run_simulation = on_run_simulation
        self._on_run_all_with_ai = on_run_all_with_ai
        self._on_update_3d_view = on_update_3d_view
        self._on_apply = on_apply

        # Public refs for DashboardApp to access after build()
        self.scene_3d: PalletScene3D | None = None
        self.viewport_toolbar: ViewportToolbar | None = None
        self.info_hud: InfoHUD | None = None
        self.layer_legend: LayerLegend | None = None
        self.run_btn = None
        self.run_all_btn = None
        self.sim_spinner = None
        self.sim_status = None
        self.sim_container = None
        self.settings_panel = None
        self.results_panel = None

        self._settings_visible = True
        self._intro_visible = True
        self._intro_card = None

    def build(self) -> None:
        """Build the full 3D View tab layout."""
        self._settings_visible = True
        self._intro_visible = True

        # --- Cold Start Hero Banner ---
        self._intro_card = (
            ui.card()
            .classes("w-full q-pa-sm q-mb-xs")
            .style("background: #e3f0ff; border-left: 4px solid #1565c0")
        )
        with self._intro_card:
            with ui.row().classes("w-full items-start no-wrap gap-2"):
                with ui.column().classes("gap-1").style("flex: 1"):
                    ui.label("Palletizing AI  —  MuJoCo + Cosmos Reason2 8B").classes(
                        "text-subtitle1 text-bold"
                    )
                    with ui.row().classes("items-center gap-0 no-wrap"):
                        for label, sub in [
                            ("GENERATE", "10 patterns"),
                            ("SIMULATE", "physics"),
                            ("SELECT", "VLM"),
                            ("EXPLAIN", "AI"),
                        ]:
                            ui.label(label).classes("text-caption text-bold text-blue-8")
                            ui.label(f"({sub})").classes("text-caption text-grey-7 q-mr-xs")
                            if label != "EXPLAIN":
                                ui.label("→").classes("text-caption text-grey-5 q-mx-xs")
                    with ui.row().classes("items-center gap-2 q-mt-xs"):
                        for step, desc in [
                            ("①", "Configure box / pallet"),
                            ("②", "Run Simulation"),
                            ("③", "AI Recommend"),
                        ]:
                            ui.label(step).classes("text-caption text-bold text-blue-8")
                            ui.label(desc).classes("text-caption text-grey-8 q-mr-md")
                ui.button(
                    icon="close",
                    on_click=self.hide_intro,
                ).props("flat dense round").tooltip("Close")

        with ui.card().classes("w-full q-pa-sm"):  # Top Action Bar
            with ui.row().classes("w-full items-center gap-2 no-wrap"):
                btn = ui.button(icon="menu", on_click=self.toggle_settings)
                btn.props("flat dense round").tooltip("Toggle Settings (S)")
                ui.separator().props("vertical").classes("q-mx-xs")
                ui.select(
                    label="Pattern",
                    options=self._pattern_names,
                    value=self._state.selected_pattern,
                    on_change=lambda e: self._on_pattern_change(e.value),
                ).style("min-width: 200px")
                ui.separator().props("vertical").classes("q-mx-xs")
                ui.button("Render", on_click=self._on_update_3d_view, icon="refresh").props(
                    "no-wrap outline color=primary"
                )
                self.run_btn = (
                    ui.button(
                        "Run Simulation",
                        on_click=self._on_run_simulation,
                        icon="play_arrow",
                    )
                    .classes("bg-primary text-white")
                    .props("no-wrap")
                )
                self.sim_spinner = ui.spinner("dots", size="lg")
                self.sim_spinner.set_visibility(False)
                self.sim_status = (
                    ui.label("Ready")
                    .classes("text-body2")
                    .style(
                        "max-width: 250px; white-space: nowrap; overflow: hidden; "
                        "text-overflow: ellipsis"
                    )
                )
                ui.button(
                    icon="help_outline",
                    on_click=self.show_intro,
                ).props("flat dense round").tooltip("Show intro banner")
                ui.space()

        with ui.row().classes("w-full no-wrap gap-0 q-mt-xs").style("flex: 1; min-height: 0"):
            self.settings_panel = ui.column().style(_SETTINGS_ON)
            with self.settings_panel:
                build_controls_panel(
                    self._state,
                    on_box_change=self._on_box_change,
                    on_cog_change=self._on_cog_change,
                    on_layers_change=self._on_layers_change,
                    on_pallet_change=self._on_pallet_change,
                    on_sim_change=self._on_sim_change,
                    on_apply=self._on_apply,
                )

            with ui.column().style(
                "flex: 1; min-width: 400px; height: 100%; overflow: hidden; position: relative"
            ):
                self.scene_3d = PalletScene3D()
                click_handler = handle_box_click(
                    self.scene_3d, self._state, self._on_update_3d_view
                )
                self.scene_3d.create(
                    width=800,
                    height=600,
                    background_color="#2b2b2b",
                    grid=(2, 20),
                    on_click=click_handler,
                )
                self.scene_3d.apply_responsive_sizing()
                self.viewport_toolbar = ViewportToolbar(self.scene_3d)
                self.viewport_toolbar.build()
                self.info_hud = InfoHUD()
                self.info_hud.build()
                self.layer_legend = LayerLegend()
                self.layer_legend.build()

            self.results_panel = ui.column().style(
                "width: 280px; min-width: 280px; border-left: 1px solid #d0d0d0; "
                "padding: 8px; overflow-y: auto; "
                "background: #fafafa; box-shadow: -2px 0 8px rgba(0,0,0,0.08)"
            )
            with self.results_panel:
                ui.label("Simulation Results").classes("text-subtitle2 text-grey-7")
                self.sim_container = ui.column().classes("w-full gap-2")

        # Keyboard shortcuts for viewport
        setup_keyboard_shortcuts(
            self.scene_3d,
            on_run_simulation=self._on_run_simulation,
            on_toggle_settings=self.toggle_settings,
            toolbar=self.viewport_toolbar,
        )

        # Initial render (must be after scene_3d is created)
        self._on_update_3d_view()

    def hide_intro(self) -> None:
        """Hide the cold-start hero banner."""
        self._intro_visible = False
        self._intro_card.set_visibility(False)

    def show_intro(self) -> None:
        """Show the cold-start hero banner."""
        self._intro_visible = True
        self._intro_card.set_visibility(True)

    def toggle_settings(self) -> None:
        """Toggle the settings panel visibility with animation."""
        self._settings_visible = not self._settings_visible
        self.settings_panel.style(_SETTINGS_ON if self._settings_visible else _SETTINGS_OFF)
        ui.run_javascript('setTimeout(() => window.dispatchEvent(new Event("resize")), 350)')

    @property
    def intro_visible(self) -> bool:
        """Whether the intro banner is currently visible."""
        return self._intro_visible
