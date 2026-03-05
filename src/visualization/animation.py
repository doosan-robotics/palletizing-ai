"""Simulation replay widget displaying recorded shake/tilt GIF animations."""

from __future__ import annotations

import base64

from nicegui import ui


class SimulationReplay:
    """Display recorded simulation GIFs side-by-side with labels.

    Shows shake test GIF (left) and tilt test GIF (right) as inline
    base64-encoded images that auto-loop natively via GIF format.
    """

    def __init__(self) -> None:
        self._container: ui.row | None = None

    def build(self, shake_gif: bytes, tilt_gif: bytes) -> None:
        """Render side-by-side GIF replay with labels.

        Args:
            shake_gif: Animated GIF bytes from shake test recording.
            tilt_gif: Animated GIF bytes from tilt test recording.
        """
        if not shake_gif and not tilt_gif:
            return

        self._container = ui.row().classes("w-full justify-center gap-4 q-my-sm")
        with self._container:
            if shake_gif:
                self._build_gif_card("Shake Test", "vibration", shake_gif)
            if tilt_gif:
                self._build_gif_card("Tilt Test", "rotate_right", tilt_gif)

    def _build_gif_card(self, title: str, icon: str, gif_bytes: bytes) -> None:
        """Build a single GIF card with title and image."""
        b64 = base64.b64encode(gif_bytes).decode("ascii")
        with ui.card().classes("q-pa-sm").style("max-width: 100%"):
            with ui.row().classes("items-center gap-1 q-mb-xs"):
                ui.icon(icon, size="sm").classes("text-primary")
                ui.label(title).classes("text-subtitle2")
            ui.image(f"data:image/gif;base64,{b64}").style(
                "max-width: 100%; height: auto; border-radius: 4px; background: #2b2b2b"
            )

    def clear(self) -> None:
        """Remove the replay display."""
        if self._container:
            self._container.clear()
            self._container = None
