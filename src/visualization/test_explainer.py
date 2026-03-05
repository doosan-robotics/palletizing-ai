"""CSS-animated explanation cards for shake and tilt stability tests.

These cards help reviewers understand what each stability test does
before seeing actual results.
"""

from __future__ import annotations

from nicegui import ui

_SHAKE_HTML = """<style>
@keyframes shake-boxes {
  0%,100% { transform: translateX(0); }
  25%     { transform: translateX(6px); }
  75%     { transform: translateX(-6px); }
}
@keyframes arrow-pulse { 0%,100% { opacity:0.4; } 50% { opacity:1; } }
.shake-scene { display:flex; flex-direction:column; align-items:center; gap:4px;
               background:#1e1e1e; border-radius:6px; padding:10px; width:180px; }
.pallet-rect { width:160px; height:14px; background:#888; border-radius:2px; }
.box-row  { display:flex; gap:4px; animation:shake-boxes 0.8s ease-in-out infinite; }
.box-rect { width:28px; height:22px; background:#2277dd; border-radius:2px; opacity:.9; }
.arrows   { display:flex; justify-content:space-between; width:140px; margin-top:2px; }
.arrow    { font-size:18px; color:#dd7711; animation:arrow-pulse 0.8s ease-in-out infinite; }
.arrow.r  { animation-delay:0.4s; }
</style>
<div class="shake-scene">
  <div class="box-row">
    <div class="box-rect"></div><div class="box-rect"></div><div class="box-rect"></div>
    <div class="box-rect"></div><div class="box-rect"></div>
  </div>
  <div class="pallet-rect"></div>
  <div class="arrows"><span class="arrow">&#8592;</span><span class="arrow r">&#8594;</span></div>
</div>"""

_TILT_HTML = """<style>
@keyframes tilt-platform { 0%,100% { transform:rotate(0deg); } 50% { transform:rotate(15deg); } }
@keyframes grav-rot      { 0%,100% { transform:rotate(0deg); } 50% { transform:rotate(15deg); } }
.tilt-scene   { display:flex; flex-direction:column; align-items:center; gap:4px;
                background:#1e1e1e; border-radius:6px; padding:10px; width:180px;
                height:90px; justify-content:center; position:relative; }
.tilt-wrap    { transform-origin:left center; animation:tilt-platform 3s ease-in-out infinite;
                display:flex; flex-direction:column; align-items:center; gap:3px; }
.tilt-boxes   { display:flex; gap:4px; }
.tilt-box     { width:28px; height:22px; background:#2277dd; border-radius:2px; opacity:.9; }
.tilt-pallet  { width:150px; height:10px; background:#888; border-radius:2px; }
.grav-arrow   { position:absolute; right:14px; top:12px; font-size:22px; color:#dd7711;
                animation:grav-rot 3s ease-in-out infinite; transform-origin:top center; }
</style>
<div class="tilt-scene">
  <div class="tilt-wrap">
    <div class="tilt-boxes">
      <div class="tilt-box"></div><div class="tilt-box"></div>
      <div class="tilt-box"></div><div class="tilt-box"></div>
    </div>
    <div class="tilt-pallet"></div>
  </div>
  <span class="grav-arrow">&#8595;</span>
</div>"""

_MEASURES = "Measures: displacement (mm) · rotation (deg) · topple"


def build_shake_card(container, state=None) -> None:
    """Render an explanation card for the shake (vibration) stability test."""
    with container:
        with ui.card().classes("q-pa-md").style("min-width:260px"):
            with ui.row().classes("items-center gap-2 q-mb-sm"):
                ui.icon("vibration").style("color:#2277dd; font-size:1.6rem")
                ui.label("Shake Test (Vibration)").classes("text-subtitle1 text-bold")
            ui.html(_SHAKE_HTML)
            ui.separator().classes("q-my-sm")
            ui.label("Parameters").classes("text-caption text-bold text-grey-5")
            with ui.column().classes("q-gutter-xs"):
                freq = (
                    f"{state.frequency_x_hz:.1f}"
                    if state and hasattr(state, "frequency_x_hz")
                    else "2.0"
                )
                amp = f"{state.shake_amplitude_n:.1f}" if state else "5.0"
                ui.label(f"• Frequency: {freq} Hz")
                ui.label(f"• Amplitude: ramp to {amp} N")
                ui.label("• Duration: ~5 s")
            ui.separator().classes("q-my-sm")
            ui.label(_MEASURES).classes("text-caption text-grey-5")


def build_tilt_card(container, state=None) -> None:
    """Render an explanation card for the tilt (incline) stability test."""
    with container:
        with ui.card().classes("q-pa-md").style("min-width:260px"):
            with ui.row().classes("items-center gap-2 q-mb-sm"):
                ui.icon("rotate_right").style("color:#dd7711; font-size:1.6rem")
                ui.label("Tilt Test (Incline)").classes("text-subtitle1 text-bold")
            ui.html(_TILT_HTML)
            ui.separator().classes("q-my-sm")
            ui.label("Parameters").classes("text-caption text-bold text-grey-5")
            with ui.column().classes("q-gutter-xs"):
                angle = f"{state.tilt_angle_deg:.0f}" if state else "22"
                ui.label(f"• Max angle: {angle}°")
                ui.label("• Duration: 3 s")
            ui.separator().classes("q-my-sm")
            ui.label(_MEASURES).classes("text-caption text-grey-5")


def build_combined(container, state) -> None:
    """Render both explanation cards side-by-side with live param values from state.

    Args:
        container: NiceGUI container element to render into.
        state: Object with ``shake_amplitude_n: float`` and ``tilt_angle_deg: float``.
    """
    with container:
        ui.label("Stability Test Explanations").classes("text-h6 q-mb-sm")
        with ui.row().classes("gap-4 flex-wrap"):
            shake_col = ui.column()
            build_shake_card(shake_col, state)
            with shake_col:
                ui.label(f"Current amplitude: {state.shake_amplitude_n:.1f} N").classes(
                    "text-caption text-grey-6 q-mt-xs"
                )
            tilt_col = ui.column()
            build_tilt_card(tilt_col, state)
            with tilt_col:
                ui.label(f"Current max angle: {state.tilt_angle_deg:.1f}°").classes(
                    "text-caption text-grey-6 q-mt-xs"
                )
