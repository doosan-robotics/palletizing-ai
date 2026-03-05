"""Offscreen camera rendering for palletizing simulation.

Reference: nvidia-doosan-umanoide/envs/camera.py (Copy level)
CameraManager and _numpy_to_png copied as-is.
"""

from __future__ import annotations

import os
import threading

# Headless EGL: only when GPU render device exists (avoids SIGABRT on CI without GPU).
# Without DISPLAY and without this, MuJoCo uses its default backend.
if "MUJOCO_GL" not in os.environ and not os.environ.get("DISPLAY"):
    _has_gpu = os.path.exists("/dev/dri/renderD128") or any(
        os.path.exists(f"/dev/nvidia{i}") for i in range(4)
    )
    if _has_gpu:  # pragma: no cover
        os.environ["MUJOCO_GL"] = "egl"

import mujoco  # noqa: E402
import numpy as np

# MuJoCo EGL renderer is not thread-safe — serialize all render calls.
_RENDER_LOCK = threading.Lock()


class CameraManager:
    """Manages offscreen rendering for named cameras in a MuJoCo model."""

    def __init__(self, model: mujoco.MjModel, data: mujoco.MjData):
        self._model = model
        self._data = data

    def render_numpy(self, camera_name: str, width: int = 640, height: int = 480) -> np.ndarray:
        """Render camera view as HxWx3 uint8 numpy array."""
        cam_id = mujoco.mj_name2id(self._model, mujoco.mjtObj.mjOBJ_CAMERA, camera_name)
        if cam_id < 0:
            raise ValueError(f"Camera '{camera_name}' not found in model")
        with _RENDER_LOCK:
            renderer = mujoco.Renderer(self._model, height=height, width=width)
            try:
                renderer.update_scene(self._data, camera=camera_name)
                img = renderer.render()
            finally:
                renderer.close()
        return img

    def render(self, camera_name: str, width: int = 640, height: int = 480) -> bytes:
        """Render camera view as PNG bytes."""
        img = self.render_numpy(camera_name, width, height)
        return _numpy_to_png(img)


def _numpy_to_png(img: np.ndarray) -> bytes:
    """Convert HxWx3 uint8 array to PNG bytes (no PIL dependency)."""
    import struct
    import zlib

    h, w, _ = img.shape
    raw_data = bytearray()
    for row in img:
        raw_data.append(0)
        raw_data.extend(row.tobytes())
    compressed = zlib.compress(bytes(raw_data))

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        c = chunk_type + data
        crc = struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
        return struct.pack(">I", len(data)) + c + crc

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", compressed) + _chunk(b"IEND", b"")


def _overlay_segment_edges(
    base: np.ndarray, model: mujoco.MjModel, data: mujoco.MjData,
    camera: str, width: int, height: int,
    edge_color: tuple[int, int, int] = (0, 0, 0),
) -> np.ndarray:
    """Overlay geom boundary edges onto a rendered image.

    Renders the scene with segmentation to detect per-geom regions,
    then draws dark edges where adjacent pixels belong to different geoms.

    Args:
        base: HxWx3 uint8 base image to draw edges on.
        model: MuJoCo model.
        data: MuJoCo data.
        camera: Camera name.
        width: Image width.
        height: Image height.
        edge_color: RGB color for edge pixels.

    Returns:
        HxWx3 uint8 image with edges overlaid.
    """
    with _RENDER_LOCK:
        renderer = mujoco.Renderer(model, height=height, width=width)
        try:
            renderer.update_scene(data, camera=camera)
            renderer.enable_segmentation_rendering()
            seg = renderer.render()
        finally:
            renderer.disable_segmentation_rendering()
            renderer.close()

    # seg shape: HxWx3 float — channel 0 is geom ID (-1 for background)
    geom_ids = seg[:, :, 0].astype(np.int32)

    # Detect edges: mark pixel where its right/bottom neighbor differs (1px thin)
    edge_mask = np.zeros(geom_ids.shape, dtype=bool)
    edge_mask[:-1, :] |= geom_ids[:-1, :] != geom_ids[1:, :]
    edge_mask[:, :-1] |= geom_ids[:, :-1] != geom_ids[:, 1:]

    result = base.copy()
    result[edge_mask] = edge_color
    return result


def render_pattern_isoview(
    xml: str, width: int = 640, height: int = 480, *, edges: bool = False,
) -> bytes:
    """Render isometric-view PNG of a pattern scene.

    Uses the 'iso_view' camera for 3D perspective that reveals layer structure,
    box orientation, and stacking gaps — critical visual features for VLM analysis.

    Args:
        xml: MJCF XML string (must contain a camera named 'iso_view').
        width: Image width in pixels.
        height: Image height in pixels.
        edges: If True, overlay dark geom-boundary edges for clearer box separation.

    Returns:
        PNG image as bytes.
    """
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    cam = CameraManager(model, data)
    if not edges:
        return cam.render("iso_view", width=width, height=height)
    base = cam.render_numpy("iso_view", width=width, height=height)
    composited = _overlay_segment_edges(base, model, data, "iso_view", width, height)
    return _numpy_to_png(composited)


def render_with_contact_forces(
    xml: str,
    camera_name: str = "iso_view",
    width: int = 640,
    height: int = 480,
) -> bytes:
    """Render scene with contact force arrows visible.

    Enables MuJoCo's built-in contact force visualization via mjVIS_CONTACTFORCE.
    Useful for debugging stability and demonstrating how forces propagate.

    Args:
        xml: MJCF XML string.
        camera_name: Camera to render from.
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        PNG image as bytes.
    """
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    # Step forward to generate contacts
    mujoco.mj_step(model, data)
    mujoco.mj_forward(model, data)
    with _RENDER_LOCK:
        renderer = mujoco.Renderer(model, height=height, width=width)
        try:
            opt = mujoco.MjvOption()
            opt.flags[mujoco.mjtVisFlag.mjVIS_CONTACTFORCE] = True
            renderer.update_scene(data, camera=camera_name, scene_option=opt)
            img = renderer.render()
        finally:
            renderer.close()
    return _numpy_to_png(img)


def render_pattern_topview(xml: str, width: int = 640, height: int = 480) -> bytes:
    """Render top-view PNG of a pattern scene.

    Loads the MJCF XML, runs mj_forward for initial state, and renders
    from the 'top_view' camera.

    Args:
        xml: MJCF XML string (must contain a camera named 'top_view').
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        PNG image as bytes.
    """
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    cam = CameraManager(model, data)
    return cam.render("top_view", width=width, height=height)
