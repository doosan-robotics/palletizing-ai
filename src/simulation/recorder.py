"""MuJoCo simulation frame recorder for GIF generation."""

from __future__ import annotations

import io

import numpy as np

try:
    from PIL import Image

    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False


class FrameRecorder:
    """Records MuJoCo simulation frames and encodes to GIF.

    Uses lazy CameraManager construction per frame to avoid stale
    model/data references after engine.load_scene() calls.
    """

    def __init__(
        self,
        engine,  # MuJoCoEngine - not type-hinted to avoid circular import
        camera_name: str = "iso_view",
        width: int = 320,
        height: int = 240,
        capture_interval: int = 100,
        edges: bool = False,
    ) -> None:
        """Initialize the FrameRecorder.

        Args:
            engine: MuJoCoEngine instance to capture frames from.
            camera_name: MuJoCo camera name used for rendering.
            width: Frame width in pixels.
            height: Frame height in pixels.
            capture_interval: Capture one frame every N simulation steps.
            edges: If True, overlay geom-boundary edges (wireframe-like) on each frame.
        """
        self._engine = engine
        self._camera_name = camera_name
        self._width = width
        self._height = height
        self._interval = capture_interval
        self._edges = edges
        self._step_count = 0
        self._frames: list[np.ndarray] = []

    def on_step(self) -> None:
        """Callback for MuJoCoEngine.on_step. Captures frame every N steps."""
        self._step_count += 1
        if self._step_count % self._interval == 0:
            self._capture()

    def _capture(self) -> None:
        """Capture current frame with lazy CameraManager (AD-2)."""
        from src.simulation.camera import CameraManager, _overlay_segment_edges

        cam = CameraManager(self._engine.model, self._engine.data)
        frame = cam.render_numpy(self._camera_name, self._width, self._height)
        if self._edges:
            frame = _overlay_segment_edges(
                frame,
                self._engine.model,
                self._engine.data,
                self._camera_name,
                self._width,
                self._height,
            )
        self._frames.append(frame.copy())

    def to_gif_bytes(self, duration_ms: int = 67) -> bytes:
        """Encode frames as animated GIF. Returns b'' if Pillow unavailable."""
        if not HAS_PILLOW or not self._frames:
            return b""
        images = [Image.fromarray(f) for f in self._frames]
        buf = io.BytesIO()
        images[0].save(
            buf,
            format="GIF",
            save_all=True,
            append_images=images[1:],
            duration=duration_ms,
            loop=0,
            optimize=True,
        )
        return buf.getvalue()

    @property
    def frame_count(self) -> int:
        """Return number of captured frames."""
        return len(self._frames)

    def reset(self) -> None:
        """Clear all captured frames and reset step counter."""
        self._frames.clear()
        self._step_count = 0
