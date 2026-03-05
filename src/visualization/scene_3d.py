"""NiceGUI 3D pallet scene rendering.

Renders pallets and boxes using NiceGUI ui.scene (Three.js based).
Both MuJoCo and NiceGUI use Z-up. No axis swap needed.
Sizes: NiceGUI Box(width, height, depth) = full-size (not half!).
"""

from __future__ import annotations

from nicegui import ui

from src.models.box import Box
from src.models.pallet import Pallet
from src.models.placement import PatternResult
from src.visualization.heatmap_colors import displacement_to_color

# Alias preserved for backward compatibility (tests import this name)
_displacement_to_color = displacement_to_color

PALLET_COLOR = "#996644"
BOX_COLOR = "#c8a06e"  # Cardboard brown
EDGE_COLOR = "#555555"
HIGHLIGHT_COLOR = "#ffff00"
BOX_OPACITY = 0.95
MAX_WIREFRAME_BOXES = 150  # Skip edges for very large box counts

# Layer colors used by layer_legend.py for UI indicators (not for box rendering)
LAYER_COLORS = [
    ("#2277dd", "#66aaff"),  # blue
    ("#22aa44", "#66dd88"),  # green
    ("#dd7711", "#ffaa44"),  # orange
    ("#aa22aa", "#dd66dd"),  # purple
    ("#dd2222", "#ff6666"),  # red
    ("#cccc00", "#ffff66"),  # yellow
    ("#449999", "#77cccc"),  # teal
    ("#774422", "#aa7744"),  # brown
]


class PalletScene3D:
    """NiceGUI ui.scene based 3D pallet rendering.

    NiceGUI uses Z-up by default. No axis conversion needed.
    Sizes: NiceGUI Box(width, height, depth) = full-size (not half!).
    """

    # Camera view presets: {name: (x, y, z, look_at_x, look_at_y, look_at_z)}
    VIEW_PRESETS: dict[str, tuple[float, float, float, float, float, float]] = {
        "iso": (2.0, -2.5, 2.2, 0.0, 0.0, 0.5),
        "top": (0.0, 0.0, 4.0, 0.0, 0.0, 0.0),
        "front": (0.0, -3.5, 1.0, 0.0, 0.0, 0.5),
        "right": (3.5, 0.0, 1.0, 0.0, 0.0, 0.5),
    }

    def __init__(self) -> None:
        self.scene: ui.scene | None = None
        self._box_placements: list = []  # Store placements for click lookup
        self._selected_box_index: int | None = None

    def create(
        self,
        width: int = 800,
        height: int = 600,
        background_color: str = "#eee",
        grid: bool | tuple[int, int] = True,
        on_click: callable | None = None,
    ) -> ui.scene:
        """Create and return a ui.scene element.

        Args:
            width: Scene width in pixels.
            height: Scene height in pixels.
            background_color: Background color hex string.
            grid: Grid config (True for default, or (size, divisions) tuple).
            on_click: Optional click event handler.
        """
        kwargs = dict(width=width, height=height, background_color=background_color, grid=grid)
        if on_click is not None:
            kwargs["on_click"] = on_click
        self.scene = ui.scene(**kwargs)
        self.scene.move_camera(x=2.0, y=-2.5, z=2.2, look_at_x=0, look_at_y=0, look_at_z=0.5)
        return self.scene

    def apply_responsive_sizing(self) -> None:
        """Make scene fill container and auto-resize canvas on layout changes."""
        if self.scene is None:
            return
        self.scene.style("width:100%; flex:1; min-height:0")
        scene_id = self.scene.id
        ui.add_body_html(
            f"<script>requestAnimationFrame(() => {{"
            f'const el = document.getElementById("c{scene_id}");'
            f'if (el) new ResizeObserver(() => window.dispatchEvent(new Event("resize")))'
            f".observe(el);"
            f"}})</script>"
        )

    def render_pallet(self, pallet: Pallet) -> None:
        """Render pallet as a fixed colored box."""
        if self.scene is None:
            return
        lm, wm, hm = pallet.to_meters()
        center_z = hm / 2
        with self.scene:
            self.scene.box(lm, wm, hm).material(PALLET_COLOR).move(0, 0, center_z).with_name(
                "pallet"
            )

    def render_pallet_edges(self, pallet: Pallet) -> None:
        """Render pallet boundary wireframe with edge lines and corner markers."""
        if self.scene is None:
            return
        lm, wm, hm = pallet.to_meters()
        hl, hw = lm / 2, wm / 2
        corners_bot = [(-hl, -hw, 0), (hl, -hw, 0), (hl, hw, 0), (-hl, hw, 0)]
        corners_top = [(-hl, -hw, hm), (hl, -hw, hm), (hl, hw, hm), (-hl, hw, hm)]
        with self.scene:
            for i in range(4):
                self.scene.line(corners_bot[i], corners_bot[(i + 1) % 4]).material("#ffcc88")
                self.scene.line(corners_top[i], corners_top[(i + 1) % 4]).material("#ffcc88")
                self.scene.line(corners_bot[i], corners_top[i]).material("#ffcc88")
            for cx, cy in [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]:
                self.scene.sphere(0.008).material("#ffaa44").move(cx, cy, hm)

    def render_single_box(
        self,
        box: Box,
        position_m: tuple[float, float, float],
    ) -> None:
        """Render a single box at the given (x, y, z_center) position."""
        if self.scene is None:
            return
        lm, wm, hm = box.to_meters()
        x, y, z = position_m
        with self.scene:
            self.scene.box(lm, wm, hm).material(BOX_COLOR, opacity=BOX_OPACITY).move(
                x, y, z
            ).with_name("box_0")

    def render_pattern(
        self,
        box: Box,
        result: PatternResult,
        highlighted_index: int | None = None,
        displacement_mm: list[float] | None = None,
        max_expected_mm: float = 4.0,
    ) -> None:
        """Render complete pattern: cardboard-brown boxes + black wireframe edges.

        All boxes are uniform cardboard brown with black wireframe edges.
        ROTATED_90 boxes swap length/width dimensions.
        If highlighted_index is given, that box renders in yellow with a wireframe overlay.
        If displacement_mm is provided, colors map green(0mm)→yellow(2mm)→red(5mm+).
        """
        if self.scene is None:
            return
        lm, wm, hm = box.to_meters()
        _, _, bhz = box.mujoco_half_size()
        total = len(result.placements)
        draw_edges = total <= MAX_WIREFRAME_BOXES
        max_z = 0.0

        with self.scene:
            for i, placement in enumerate(result.placements):
                color = BOX_COLOR
                z_center = placement.z_center_m(bhz)
                max_z = max(max_z, z_center + bhz)

                if placement.orientation == "ROTATED_90":
                    box_x, box_y = wm, lm
                else:
                    box_x, box_y = lm, wm
                if displacement_mm and i < len(displacement_mm):
                    color = displacement_to_color(displacement_mm[i], max_expected_mm)
                elif i == highlighted_index:
                    color = HIGHLIGHT_COLOR
                (
                    self.scene.box(box_x, box_y, hm)
                    .material(color, opacity=BOX_OPACITY)
                    .move(placement.x_m, placement.y_m, z_center)
                    .with_name(f"box_{i}")
                )
                if i == highlighted_index:
                    (
                        self.scene.box(box_x * 1.03, box_y * 1.03, hm * 1.03, wireframe=True)
                        .material("#ffffff")
                        .move(placement.x_m, placement.y_m, z_center)
                        .with_name("selection_overlay")
                    )
                # Black wireframe edges for box distinction
                if draw_edges:
                    self._draw_box_edges(placement.x_m, placement.y_m, z_center, box_x, box_y, hm)

        self._box_placements = list(result.placements)
        self._auto_camera(box, result, max_z)

    def set_view(self, preset: str, duration: float = 0.5) -> None:
        """Animate camera to a named view preset."""
        if self.scene is None or preset not in self.VIEW_PRESETS:
            return
        x, y, z, lx, ly, lz = self.VIEW_PRESETS[preset]
        self.scene.move_camera(
            x=x, y=y, z=z, look_at_x=lx, look_at_y=ly, look_at_z=lz, duration=duration
        )

    def zoom_to_fit(
        self,
        pallet_l_m: float,
        pallet_w_m: float,
        stack_height_m: float,
        duration: float = 0.5,
    ) -> None:
        """Zoom camera to frame the entire pallet + box arrangement.

        Args:
            pallet_l_m: Pallet length in meters
            pallet_w_m: Pallet width in meters
            stack_height_m: Total stack height (pallet height + boxes height) in meters
            duration: Animation duration in seconds
        """
        if self.scene is None:
            return
        max_dim = max(pallet_l_m, pallet_w_m, stack_height_m)
        dist = max_dim * 1.8  # distance factor for good framing
        center_z = stack_height_m / 2
        # Use isometric-like angle
        self.scene.move_camera(
            x=dist * 0.6,
            y=-dist * 0.75,
            z=dist * 0.65,
            look_at_x=0,
            look_at_y=0,
            look_at_z=center_z,
            duration=duration,
        )

    def get_box_info(self, box_index: int) -> dict | None:
        """Get placement info for a box by its index."""
        if 0 <= box_index < len(self._box_placements):
            p = self._box_placements[box_index]
            return {
                "index": box_index,
                "layer": p.layer,
                "x_m": p.x_m,
                "y_m": p.y_m,
                "z_bottom_m": p.z_bottom_m,
                "orientation": p.orientation,
            }
        return None

    def select_box(self, index: int) -> dict | None:
        """Select a box by index, returning its info."""
        info = self.get_box_info(index)
        if info is not None:
            self._selected_box_index = index
        return info

    def clear_selection(self) -> None:
        """Clear the current box selection."""
        self._selected_box_index = None

    def _draw_box_edges(
        self, cx: float, cy: float, cz: float, w: float, h: float, d: float
    ) -> None:
        """Draw 12 bold black wireframe edges around a box."""
        if self.scene is None:
            return
        hw, hh, hd = w / 2, h / 2, d / 2
        corners = [
            (cx - hw, cy - hh, cz - hd),
            (cx + hw, cy - hh, cz - hd),
            (cx + hw, cy + hh, cz - hd),
            (cx - hw, cy + hh, cz - hd),
            (cx - hw, cy - hh, cz + hd),
            (cx + hw, cy - hh, cz + hd),
            (cx + hw, cy + hh, cz + hd),
            (cx - hw, cy + hh, cz + hd),
        ]
        edges = [
            (0, 1),
            (1, 2),
            (2, 3),
            (3, 0),
            (4, 5),
            (5, 6),
            (6, 7),
            (7, 4),
            (0, 4),
            (1, 5),
            (2, 6),
            (3, 7),
        ]
        for a, b in edges:
            self.scene.line(corners[a], corners[b]).material(EDGE_COLOR)

    def _auto_camera(self, box: Box, result: PatternResult, max_z: float) -> None:
        """Position camera to fit the entire pallet + stack in view."""
        if self.scene is None or not result.placements:
            return
        stack_h = max_z
        footprint = max(box.length_mm, box.width_mm) / 1000 * 2
        dist = max(stack_h * 1.8, footprint * 1.1, 1.5)
        look_z = stack_h / 2
        self.scene.move_camera(
            x=dist * 0.7,
            y=-dist * 0.7,
            z=dist * 0.5,
            look_at_x=0,
            look_at_y=0,
            look_at_z=look_z,
        )

    @property
    def selected_box_index(self) -> int | None:
        """Currently selected box index."""
        return self._selected_box_index
