"""MuJoCo physics engine wrapper for palletizing simulation.

Reference: nvidia-doosan-umanoide/envs/tote_env.py (Pattern level)
Design patterns referenced: MJCF loading, qpos teleport, mj_forward.
All code newly written for palletizing domain.
"""

from collections.abc import Callable
from typing import Any

import mujoco

from src.exceptions import SimulationError


class MuJoCoEngine:
    """MuJoCo engine managing model loading, stepping, and body queries."""

    def __init__(self) -> None:
        self.model: mujoco.MjModel | None = None
        self.data: mujoco.MjData | None = None
        self._on_step: Callable[[], None] | None = None

    @property
    def on_step(self) -> Callable[[], None] | None:
        """Callback invoked after each mj_step call."""
        return self._on_step

    @on_step.setter
    def on_step(self, callback: Callable[[], None] | None) -> None:
        self._on_step = callback

    def _check_loaded(self) -> None:
        """Raise if no scene is loaded."""
        if self.model is None or self.data is None:
            raise SimulationError("No scene loaded. Call load_scene() first.")

    def load_scene(self, mjcf_xml: str) -> None:
        """Load MJCF XML string into MuJoCo."""
        try:
            self.model = mujoco.MjModel.from_xml_string(mjcf_xml)
            self.data = mujoco.MjData(self.model)
            mujoco.mj_forward(self.model, self.data)
        except Exception as e:
            raise SimulationError(f"Failed to load MJCF: {e}") from e

    def step(self, n: int = 1) -> None:
        """Advance simulation by n timesteps."""
        self._check_loaded()
        for _ in range(n):
            mujoco.mj_step(self.model, self.data)
            if self._on_step:
                self._on_step()

    def step_seconds(self, seconds: float) -> None:
        """Advance simulation by a duration in seconds."""
        self._check_loaded()
        n_steps = int(seconds / self.model.opt.timestep)
        self.step(n_steps)

    def _get_body_attr(self, data_array: Any) -> dict[str, list[float]]:
        """Return {body_name: value} for all non-world bodies.

        Args:
            data_array: MuJoCo data array (e.g., xpos or xquat).

        Returns:
            Dictionary mapping body names to list of float values.
        """
        result: dict[str, list[float]] = {}
        for i in range(1, self.model.nbody):
            name = mujoco.mj_id2name(self.model, mujoco.mjtObj.mjOBJ_BODY, i)
            if name:
                result[name] = data_array[i].tolist()
        return result

    def get_body_positions(self) -> dict[str, list[float]]:
        """Return {body_name: [x, y, z]} for all non-world bodies."""
        self._check_loaded()
        return self._get_body_attr(self.data.xpos)

    def get_body_quaternions(self) -> dict[str, list[float]]:
        """Return {body_name: [w, x, y, z]} for all non-world bodies."""
        self._check_loaded()
        return self._get_body_attr(self.data.xquat)

    def get_contact_count(self) -> int:
        """Return number of active contacts."""
        self._check_loaded()
        return self.data.ncon

    def apply_force(self, body_name: str, force_torque: list[float]) -> None:
        """Apply external [fx, fy, fz, tx, ty, tz] to a body."""
        self._check_loaded()
        body_id = mujoco.mj_name2id(
            self.model,
            mujoco.mjtObj.mjOBJ_BODY,
            body_name,
        )
        if body_id < 0:
            raise SimulationError(f"Body '{body_name}' not found")
        self.data.xfrc_applied[body_id] = force_torque

    def set_gravity(self, gravity: list[float]) -> None:
        """Set gravity vector [gx, gy, gz]."""
        self._check_loaded()
        self.model.opt.gravity[:] = gravity

    def place_box(self, body_name: str, xyz: list[float]) -> None:
        """Teleport a freejoint body to xyz with identity orientation.

        Sets qpos position, identity quaternion, zeros velocity,
        then calls mj_forward() to update derived quantities.
        """
        self._check_loaded()
        jnt_name = f"{body_name}_joint"
        jnt_id = mujoco.mj_name2id(
            self.model,
            mujoco.mjtObj.mjOBJ_JOINT,
            jnt_name,
        )
        if jnt_id < 0:
            raise SimulationError(f"Joint '{jnt_name}' not found")

        qpos_adr = self.model.jnt_qposadr[jnt_id]
        self.data.qpos[qpos_adr : qpos_adr + 3] = xyz
        self.data.qpos[qpos_adr + 3 : qpos_adr + 7] = [1, 0, 0, 0]

        qvel_adr = self.model.jnt_dofadr[jnt_id]
        self.data.qvel[qvel_adr : qvel_adr + 6] = 0

        mujoco.mj_forward(self.model, self.data)

    def close(self) -> None:
        """Release MuJoCo resources."""
        self.model = None
        self.data = None
