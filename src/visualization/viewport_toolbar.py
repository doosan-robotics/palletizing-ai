"""Viewport toolbar, keyboard shortcuts, and click handler.

Professional 3D viewport UX components inspired by SolidWorks, Blender,
Fusion 360, Isaac Sim, and MuJoCo Viewer patterns.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nicegui import ui

from src.visualization.info_hud import InfoHUD as InfoHUD  # re-export

if TYPE_CHECKING:
    from src.visualization.scene_3d import PalletScene3D


class ViewportToolbar:
    """Floating view-preset toolbar positioned at top-right of viewport.

    Provides [Iso] [Top] [Front] [Right] | [Zoom Fit] buttons
    that trigger camera animations on PalletScene3D.
    """

    def __init__(
        self,
        scene_3d: PalletScene3D,
        on_contact_forces_change: callable | None = None,
    ) -> None:
        """Initialize toolbar with a reference to the 3D scene."""
        self._scene_3d = scene_3d
        self._fit_params: tuple[float, float, float] | None = None
        self._on_contact_forces_change = on_contact_forces_change

    def build(self) -> None:
        """Build the floating toolbar inside the current NiceGUI context.

        Must be called inside an absolutely-positioned container.
        """
        with (
            ui.row()
            .classes("items-center gap-1")
            .style(
                "position: absolute; top: 8px; right: 8px; z-index: 10; "
                "background: rgba(0,0,0,0.5); border-radius: 6px; padding: 2px 6px"
            )
        ):
            for preset, icon, tip in [
                ("iso", "3d_rotation", "Isometric (1)"),
                ("top", "vertical_align_top", "Top View (2)"),
                ("front", "panorama_horizontal", "Front View (3)"),
                ("right", "panorama_vertical", "Right View (4)"),
            ]:
                ui.button(
                    icon=icon,
                    on_click=lambda _, p=preset: self._scene_3d.set_view(p),
                ).props("flat dense round size=sm color=white").tooltip(tip)

            ui.separator().props("vertical").classes("q-mx-xs")

            ui.button(
                icon="fit_screen",
                on_click=lambda: self.zoom_fit(),
            ).props("flat dense round size=sm color=white").tooltip("Zoom to Fit (F)")

            self._contact_force_btn = (
                ui.button(
                    icon="electric_bolt",
                    on_click=self._toggle_contact_forces,
                )
                .props("flat dense round size=sm color=white")
                .tooltip("Contact Forces (C)")
            )
            self._contact_forces_on = False

            ui.button(
                icon="help_outline",
                on_click=self._show_shortcut_help,
            ).props("flat dense round size=sm color=white").tooltip("Keyboard Shortcuts (?)")

    def _show_shortcut_help(self) -> None:
        """Show keyboard shortcut help overlay dialog."""
        with ui.dialog() as dlg, ui.card().classes("q-pa-md"):
            ui.label("Keyboard Shortcuts").classes("text-h6 q-mb-sm")
            shortcuts = [
                ("1", "Isometric view"),
                ("2", "Top view"),
                ("3", "Front view"),
                ("4", "Right view"),
                ("F", "Zoom to fit"),
                ("R", "Run simulation"),
                ("S", "Toggle settings"),
                ("C", "Contact forces"),
            ]
            with ui.column().classes("gap-1"):
                for key, desc in shortcuts:
                    with ui.row().classes("items-center gap-2"):
                        ui.label(key).classes("text-bold bg-grey-3 q-px-sm q-py-xs").style(
                            "border-radius: 4px; min-width: 28px; text-align: center; font-family: monospace"
                        )
                        ui.label(desc)
            ui.button("Close", on_click=dlg.close).classes("q-mt-sm self-end")
        dlg.open()

    def _toggle_contact_forces(self) -> None:
        """Toggle contact force visualization state."""
        self._contact_forces_on = not self._contact_forces_on
        color = "yellow" if self._contact_forces_on else "white"
        self._contact_force_btn.props(f"color={color}")
        if self._on_contact_forces_change:
            self._on_contact_forces_change(self._contact_forces_on)

    @property
    def contact_forces_on(self) -> bool:
        """Whether contact force visualization is active."""
        return self._contact_forces_on

    def zoom_fit(self) -> None:
        """Trigger zoom-to-fit using stored pattern dimensions."""
        if self._fit_params is not None:
            self._scene_3d.zoom_to_fit(*self._fit_params)

    def update_fit_params(
        self, pallet_l_m: float, pallet_w_m: float, stack_height_m: float
    ) -> None:
        """Store latest dimensions for zoom-to-fit.

        Args:
            pallet_l_m: Pallet length in meters.
            pallet_w_m: Pallet width in meters.
            stack_height_m: Stack height in meters.
        """
        self._fit_params = (pallet_l_m, pallet_w_m, stack_height_m)


def setup_keyboard_shortcuts(
    scene_3d: PalletScene3D,
    on_run_simulation: callable,
    on_toggle_settings: callable,
    toolbar: ViewportToolbar | None = None,
) -> None:
    """Register global keyboard shortcuts for viewport control.

    Keys: 1=Iso, 2=Top, 3=Front, 4=Right, F=Fit, R=Run, S=Settings.
    Ignores key events when typing in input fields.

    Args:
        scene_3d: PalletScene3D instance for camera control.
        on_run_simulation: Callback to trigger simulation.
        on_toggle_settings: Callback to toggle settings panel.
        toolbar: Optional toolbar for zoom-to-fit trigger.
    """
    view_keys = {"1": "iso", "2": "top", "3": "front", "4": "right"}

    def handle_key(e) -> None:
        """Dispatch keyboard shortcut actions."""
        # Only handle keydown, ignore repeats
        if not (e.action.keydown and not e.action.repeat):
            return
        key = e.key
        # Ignore when modifier keys are held (e.g. Ctrl+R, Cmd+S)
        if e.modifiers.shift or e.modifiers.ctrl or e.modifiers.alt or e.modifiers.meta:
            return
        if key in view_keys:
            scene_3d.set_view(view_keys[key])
        elif key.lower() == "f" and toolbar is not None:
            toolbar.zoom_fit()
        elif key.lower() == "r":
            on_run_simulation()
        elif key.lower() == "s":
            on_toggle_settings()
        elif key == "?" and toolbar is not None:
            toolbar._show_shortcut_help()

    ui.keyboard(on_key=handle_key, ignore=["input", "select", "textarea"])


def handle_box_click(
    scene_3d: PalletScene3D,
    state: object,
    on_selection_change: callable | None = None,
) -> callable:
    """Create a click handler for the 3D scene.

    Factory function that returns an on_click closure.  The closure reads
    ``state.scores`` and ``state.selected_pattern`` at click time so it always
    reflects the current pattern selection.

    Args:
        scene_3d: PalletScene3D instance for box info lookup.
        state: SessionState instance (read ``scores`` and ``selected_pattern``
               at click time to avoid stale closures).
        on_selection_change: Optional callback invoked when selection changes.

    Returns:
        Callable suitable for ``ui.scene(on_click=...)``.
    """

    def on_click(e) -> None:
        """Handle a scene click event and notify with box details."""
        if not e.hits:
            if scene_3d.selected_box_index is not None:
                scene_3d.clear_selection()
                if on_selection_change:
                    on_selection_change()
            return
        hit = e.hits[0]
        name = hit.object_name or ""

        if name == "pallet":
            ui.notify("Pallet (base platform)", type="info", position="bottom-right")
            return

        if not name.startswith("box_"):
            return

        try:
            box_idx = int(name.split("_")[1])
        except (IndexError, ValueError):
            return

        info = scene_3d.get_box_info(box_idx)
        if info is None:
            return

        msg = (
            f"Box #{info['index']} · Layer {info['layer']}\n"
            f"Pos: ({info['x_m'] * 1000:.0f}, {info['y_m'] * 1000:.0f}, "
            f"{info['z_bottom_m'] * 1000:.0f}) mm\n"
            f"Orientation: {info['orientation']}"
        )

        notify_type = "info"
        score = state.scores.get(state.selected_pattern)
        if score and score.shake_result:
            displacements = score.shake_result.per_box_displacement_mm
            if displacements:
                disp = displacements.get(f"box_{box_idx}", 0.0)
                msg += f"\nDisplacement: {disp:.2f} mm"
                if disp > 10.0:
                    notify_type = "negative"
                elif disp > 5.0:
                    notify_type = "warning"

        ui.notify(msg, type=notify_type, position="bottom-right", multi_line=True)
        scene_3d.select_box(box_idx)
        if on_selection_change:
            on_selection_change()

    return on_click
