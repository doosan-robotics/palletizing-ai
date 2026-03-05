"""Viewport info overlay HUD for the 3D scene."""

from __future__ import annotations

from nicegui import ui


class InfoHUD:
    """Viewport info overlay at bottom-left showing pattern stats.

    Displays: pattern name, box count, layer count, utilization.
    After simulation: score badge with color coding.
    """

    def __init__(self) -> None:
        """Initialize HUD with null widget references."""
        self._container: ui.column | None = None
        self._pattern_label: ui.label | None = None
        self._stats_label: ui.label | None = None
        self._score_label: ui.label | None = None
        self._selection_label: ui.label | None = None

    def build(self) -> None:
        """Build the HUD overlay inside the current NiceGUI context.

        Uses pointer-events: none so it does not block 3D interaction.
        """
        self._container = (
            ui.column()
            .classes("gap-0")
            .style(
                "position: absolute; bottom: 8px; left: 8px; z-index: 10; "
                "background: rgba(0,0,0,0.6); border-radius: 4px; padding: 4px 8px; "
                "pointer-events: none"
            )
        )
        with self._container:
            self._pattern_label = ui.label("—").style(
                "color: white; font-size: 15px; font-weight: bold"
            )
            self._stats_label = ui.label("").style("color: rgba(255,255,255,0.8); font-size: 14px")
            self._score_label = ui.label("").style("font-size: 14px; font-weight: bold")
            self._score_label.set_visibility(False)
            self._selection_label = ui.label("").style("color: #ffff00; font-size: 14px")
            self._selection_label.set_visibility(False)

    def update(
        self,
        pattern_name: str,
        total_boxes: int,
        num_layers: int,
        utilization: float,
    ) -> None:
        """Update HUD with current pattern info.

        Args:
            pattern_name: Display name of the active pattern.
            total_boxes: Total number of boxes in the pattern.
            num_layers: Number of stacking layers.
            utilization: Space utilization ratio (0.0–1.0).
        """
        if self._pattern_label:
            self._pattern_label.set_text(pattern_name)
        if self._stats_label:
            self._stats_label.set_text(
                f"{total_boxes} boxes · {num_layers} layers · {utilization:.0%} util."
            )

    def update_score(self, score: float) -> None:
        """Show score badge after simulation.

        Color codes: green >= 70, orange >= 40, red < 40.

        Args:
            score: Composite score in range 0–100.
        """
        if self._score_label is None:
            return
        if score >= 80:
            color = "#4caf50"  # green
        elif score >= 60:
            color = "#2196f3"  # blue
        elif score >= 40:
            color = "#ff9800"  # orange
        else:
            color = "#f44336"  # red
        self._score_label.style(f"color: {color}; font-size: 14px; font-weight: bold")
        self._score_label.set_text(f"Score: {score:.0f}/100")
        self._score_label.set_visibility(True)

    def clear_score(self) -> None:
        """Hide score badge (call when switching patterns before simulation)."""
        if self._score_label:
            self._score_label.set_visibility(False)

    def update_selection(self, box_info: dict | None, displacement_mm: float | None = None) -> None:
        """Show or hide selected box details in the HUD."""
        if self._selection_label is None:
            return
        if box_info is None:
            self._selection_label.set_visibility(False)
            return
        text = (
            f"▶ Box #{box_info['index']} · Layer {box_info['layer']} · "
            f"({box_info['x_m'] * 1000:.0f}, {box_info['y_m'] * 1000:.0f}, "
            f"{box_info['z_bottom_m'] * 1000:.0f})mm"
        )
        if displacement_mm is not None:
            text += f" · {displacement_mm:.1f}mm disp."
        self._selection_label.set_text(text)
        self._selection_label.set_visibility(True)
