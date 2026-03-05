"""Layer color legend overlay for the 3D viewport."""

from __future__ import annotations

from nicegui import ui

from src.visualization.scene_3d import LAYER_COLORS


class LayerLegend:
    """Viewport overlay at bottom-right showing layer color mapping."""

    def __init__(self) -> None:
        self._container: ui.row | None = None

    def build(self) -> None:
        """Build the legend overlay. Must be called inside a position:relative container."""
        self._container = (
            ui.row()
            .classes("items-center gap-1 flex-wrap")
            .style(
                "position: absolute; bottom: 8px; right: 8px; z-index: 10; "
                "background: rgba(0,0,0,0.5); border-radius: 4px; padding: 3px 6px; "
                "pointer-events: none; max-width: 300px"
            )
        )

    def update(self, num_layers: int) -> None:
        """Update legend to show colors for the given number of layers."""
        if self._container is None:
            return
        self._container.clear()
        with self._container:
            ui.html(
                '<span style="color:rgba(255,255,255,0.5);font-size:9px">'
                "Click box to inspect</span>"
            )
            for i in range(num_layers):
                base_color = LAYER_COLORS[i % len(LAYER_COLORS)][0]
                ui.html(
                    f'<span style="display:inline-flex;align-items:center;gap:2px">'
                    f'<span style="display:inline-block;width:10px;height:10px;'
                    f'background:{base_color};border-radius:2px"></span>'
                    f'<span style="color:rgba(255,255,255,0.8);font-size:10px">L{i + 1}</span>'
                    f"</span>"
                )
