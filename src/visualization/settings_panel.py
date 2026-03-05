"""Settings panel with box dimensions, physics, and simulation controls.

Provides standalone builder functions that take state and callbacks so they
can be embedded inside any NiceGUI container without coupling to DashboardApp.
"""

from __future__ import annotations

from nicegui import ui

from src.models.box import Box
from src.models.pallet import get_canonical_presets, get_preset_label
from src.models.state import SessionState

BOX_PRESETS: dict[str, dict | None] = {
    "Standard (400×300×200)": {
        "length_mm": 400,
        "width_mm": 300,
        "height_mm": 200,
        "weight_kg": 10.0,
    },
    "Heavy (400×300×200)": {"length_mm": 400, "width_mm": 300, "height_mm": 200, "weight_kg": 20.0},
    "Small (200×150×100)": {"length_mm": 200, "width_mm": 150, "height_mm": 100, "weight_kg": 3.0},
    "Tall (300×300×400)": {"length_mm": 300, "width_mm": 300, "height_mm": 400, "weight_kg": 8.0},
    "Custom": None,
}


def update_box(state: SessionState, field: str, value: float) -> bool:
    """Update a box dimension or physical property. Returns True if changed."""
    if value is None:
        return False
    if field in ("length", "width", "height") and value <= 0:
        return False
    kw = state.box.model_dump()
    if field in ("length", "width", "height"):
        kw[f"{field}_mm"] = value
    else:
        kw[field] = value
    state.box = Box(**kw)
    return True


def update_cog(state: SessionState, axis: int, value: float) -> bool:
    """Update CoG offset for a single axis (0=X, 1=Y, 2=Z). Returns True if changed."""
    if value is None:
        return False
    kw = state.box.model_dump()
    cog = list(kw["cog_offset_mm"])
    cog[axis] = value
    kw["cog_offset_mm"] = tuple(cog)
    state.box = Box(**kw)
    return True


def build_controls_panel(
    state: SessionState,
    on_box_change: callable,
    on_cog_change: callable,
    on_layers_change: callable,
    on_pallet_change: callable | None = None,
    on_sim_change: callable | None = None,
    on_apply: callable | None = None,
) -> None:
    """Build the full settings panel with collapsible sections.

    Args:
        state: Shared session state (read-only; mutations go through callbacks).
        on_box_change: Called with (field: str, value: float) on box/physics change.
        on_cog_change: Called with (axis: int, value: float) on CoG offset change.
        on_layers_change: Called with (value: int) on max-layers change.
        on_pallet_change: Called with (preset: str) on pallet preset change.
        on_sim_change: Called (no args) when simulation parameters change.
        on_apply: Called (no args) when user clicks Apply Changes to invalidate scores.
    """
    ui.label("Configuration").classes("text-subtitle2 text-bold q-mb-xs")
    build_box_section(state, on_box_change, on_apply=on_apply)
    build_stacking_section(state, on_layers_change, on_pallet_change)
    build_physics_section(state, on_box_change, on_cog_change)
    build_sim_section(state, on_sim_change=on_sim_change)


def build_box_section(
    state: SessionState,
    on_box_change: callable,
    on_apply: callable | None = None,
) -> None:
    """Box dimensions section (expanded by default).

    Args:
        state: Shared session state.
        on_box_change: Called with (field: str, value: float).
        on_apply: Called (no args) when user clicks Apply Changes to invalidate scores.
    """
    with ui.expansion("Box Dimensions", icon="inventory_2", value=True).classes("w-full"):
        updating_from_preset = False
        pending: list[bool] = [False]

        def _mark_pending() -> None:
            if not pending[0]:
                pending[0] = True
                apply_btn.set_visibility(True)
                pending_label.set_visibility(True)

        def _do_apply() -> None:
            pending[0] = False
            apply_btn.set_visibility(False)
            pending_label.set_visibility(False)
            if on_apply:
                on_apply()

        def on_preset_change(e):
            nonlocal updating_from_preset
            preset_vals = BOX_PRESETS.get(e.value)
            if preset_vals is None:
                return  # "Custom" selected — no auto-fill
            updating_from_preset = True
            for field, val in preset_vals.items():
                if field == "weight_kg":
                    on_box_change("weight_kg", val)
                else:
                    key = field.replace("_mm", "")  # "length_mm" -> "length"
                    on_box_change(key, val)
            # Update number input displays
            length_input.value = preset_vals["length_mm"]
            width_input.value = preset_vals["width_mm"]
            height_input.value = preset_vals["height_mm"]
            updating_from_preset = False
            _mark_pending()

        def on_dim_change(field, value):
            nonlocal updating_from_preset
            if not updating_from_preset:
                preset_select.value = "Custom"
            on_box_change(field, value)
            _mark_pending()

        preset_select = ui.select(
            label="Box Preset",
            options=list(BOX_PRESETS.keys()),
            value="Standard (400×300×200)",
            on_change=on_preset_change,
        ).classes("w-full")

        length_input = ui.number(
            label="Length (mm)",
            value=state.box.length_mm,
            min=50,
            max=1200,
            step=10,
            on_change=lambda e: on_dim_change("length", e.value),
        ).classes("w-full")
        width_input = ui.number(
            label="Width (mm)",
            value=state.box.width_mm,
            min=50,
            max=1000,
            step=10,
            on_change=lambda e: on_dim_change("width", e.value),
        ).classes("w-full")
        height_input = ui.number(
            label="Height (mm)",
            value=state.box.height_mm,
            min=50,
            max=1000,
            step=10,
            on_change=lambda e: on_dim_change("height", e.value),
        ).classes("w-full")

        pending_label = ui.label("Parameters changed — click Apply to re-simulate").classes(
            "text-caption text-orange-8"
        )
        pending_label.set_visibility(False)
        apply_btn = ui.button(
            "Apply Changes",
            on_click=_do_apply,
            icon="check_circle",
        ).classes("w-full bg-orange text-white q-mt-xs")
        apply_btn.set_visibility(False)


def build_stacking_section(
    state: SessionState,
    on_layers_change: callable,
    on_pallet_change: callable | None = None,
) -> None:
    """Stacking Config section: pallet preset and max layers (collapsed by default).

    Args:
        state: Shared session state.
        on_layers_change: Called with (value: int) on max-layers change.
        on_pallet_change: Called with (preset: str) on pallet preset change.
    """
    with ui.expansion("Stacking Config", icon="layers", value=False).classes("w-full"):
        if on_pallet_change is not None:
            preset_keys = get_canonical_presets()
            preset_options = {k: get_preset_label(k) for k in preset_keys}
            if state.pallet_preset not in preset_options:
                state.pallet_preset = preset_keys[0]
            ui.select(
                label="Pallet Standard",
                options=preset_options,
                value=state.pallet_preset,
                on_change=lambda e: on_pallet_change(e.value),
            ).classes("w-full")
        ui.number(
            label="Max Layers",
            value=state.max_layers,
            min=1,
            max=20,
            step=1,
            on_change=lambda e: on_layers_change(int(e.value)),
        ).classes("w-full")


def build_physics_section(
    state: SessionState,
    on_box_change: callable,
    on_cog_change: callable,
) -> None:
    """Physical properties section (collapsed by default).

    Args:
        state: Shared session state.
        on_box_change: Called with (field: str, value: float).
        on_cog_change: Called with (axis: int, value: float).
    """
    with ui.expansion("Physical Properties", icon="fitness_center").classes("w-full"):
        ui.number(
            label="Weight (kg)",
            value=state.box.weight_kg,
            min=0.1,
            max=100.0,
            step=0.5,
            on_change=lambda e: on_box_change("weight_kg", e.value),
        ).classes("w-full")
        ui.number(
            label="Friction (0-1)",
            value=state.box.friction,
            min=0.0,
            max=1.0,
            step=0.05,
            on_change=lambda e: on_box_change("friction", e.value),
        ).classes("w-full")
        ui.label("cardboard-on-wood ≈ 0.5").classes("text-caption text-grey")
        ui.label("CoG Offset (mm)").classes("text-caption").tooltip(
            "Offset from geometric center. (0,0,0) = uniform density"
        )
        with ui.row().classes("w-full gap-1"):
            for i, axis in enumerate(["X", "Y", "Z"]):
                ui.number(
                    label=axis,
                    value=state.box.cog_offset_mm[i],
                    min=-50,
                    max=50,
                    step=1,
                    on_change=lambda e, ax=i: on_cog_change(ax, e.value),
                ).classes("w-1/3")


def build_sim_section(
    state: SessionState,
    on_sim_change: callable | None = None,
) -> None:
    """Simulation settings section (collapsed by default).

    Args:
        state: Shared session state (mutated directly via setattr for sim params).
        on_sim_change: Called (no args) after a simulation parameter is updated.
    """

    def _set_and_notify(attr: str, value: float) -> None:
        setattr(state, attr, value)
        if on_sim_change:
            on_sim_change()

    with ui.expansion("Simulation Settings", icon="speed").classes("w-full"):
        ui.number(
            label="Settle time (s)",
            value=state.settle_s,
            min=0.5,
            max=5.0,
            step=0.5,
            on_change=lambda e: _set_and_notify("settle_s", e.value),
        ).classes("w-full")
        ui.label("Time for boxes to settle before testing").classes("text-caption text-grey")
        from src.models.state import SimParams

        adaptive_amp = SimParams.adaptive_start_amplitude(state.box)
        ui.number(
            label=f"Shake amplitude (N) — recommended: {adaptive_amp:.1f}N",
            value=state.shake_amplitude_n,
            min=0.5,
            max=200.0,
            step=0.5,
            on_change=lambda e: _set_and_notify("shake_amplitude_n", e.value),
        ).classes("w-full")
        ui.label("Force applied during vibration test (higher = more aggressive)").classes(
            "text-caption text-grey"
        )
        ui.number(
            label="Tilt angle (deg)",
            value=state.tilt_angle_deg,
            min=5.0,
            max=45.0,
            step=5.0,
            on_change=lambda e: _set_and_notify("tilt_angle_deg", e.value),
        ).classes("w-full")
