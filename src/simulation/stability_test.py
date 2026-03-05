"""Stability testing suite for palletizing patterns.

Reference: nvidia-doosan-umanoide/evaluation/shake_test.py (Adapt level)
Changes: ShakeTest -> 3-test StabilityTester, tote_env -> MuJoCoEngine,
         Drop/Tilt added, video recording removed.
"""

import math

from src.models.stability import ShakeConfig, StabilityResult
from src.simulation.engine import MuJoCoEngine
from src.simulation.metrics import compute_displacement, compute_rotation_angle, detect_topple


class StabilityTester:
    """Execute shake and tilt stability tests on pattern configurations."""

    def __init__(self, engine: MuJoCoEngine) -> None:
        self.engine = engine

    def _record_initial_state(self, box_names: list[str]) -> tuple[dict, dict]:
        """Record initial positions and quaternions for all boxes."""
        positions = self.engine.get_body_positions()
        quaternions = self.engine.get_body_quaternions()
        init_pos = {name: positions[name] for name in box_names}
        init_quat = {name: quaternions[name] for name in box_names}
        return init_pos, init_quat

    def _measure_results(
        self,
        box_names: list[str],
        init_pos: dict[str, list[float]],
        init_quat: dict[str, list[float]],
        test_type: str,
        duration_s: float,
        topple_threshold_n: float | None = None,
    ) -> StabilityResult:
        """Measure displacement, rotation, topple for all boxes after test."""
        positions = self.engine.get_body_positions()
        quaternions = self.engine.get_body_quaternions()

        per_box_disp: dict[str, float] = {}
        per_box_rot: dict[str, float] = {}
        toppled: list[str] = []

        for name in box_names:
            pos = positions.get(name, [0, 0, 0])
            quat = quaternions.get(name, [1, 0, 0, 0])
            disp = compute_displacement(init_pos[name], pos)
            rot = compute_rotation_angle(init_quat[name], quat)
            per_box_disp[name] = disp
            per_box_rot[name] = rot
            if detect_topple(init_pos[name], pos, init_quat[name], quat):
                toppled.append(name)

        displacements = list(per_box_disp.values())
        rotations = list(per_box_rot.values())
        max_disp = max(displacements) if displacements else 0.0
        mean_disp = sum(displacements) / len(displacements) if displacements else 0.0
        max_rot = max(rotations) if rotations else 0.0

        return StabilityResult(
            test_type=test_type,
            max_displacement_mm=max_disp,
            mean_displacement_mm=mean_disp,
            max_rotation_deg=max_rot,
            toppled_count=len(toppled),
            total_boxes=len(box_names),
            survived_count=len(box_names) - len(toppled),
            per_box_displacement_mm=per_box_disp,
            per_box_rotation_deg=per_box_rot,
            toppled_boxes=toppled,
            duration_s=duration_s,
            topple_threshold_n=topple_threshold_n,
        )

    def run_shake_test(
        self, box_names: list[str], config: ShakeConfig | None = None
    ) -> StabilityResult:
        """Sinusoidal force sweep applied directly to each box.

        Each box receives identical lateral force; interlocked boxes resist
        movement through neighbor contact constraints, producing lower
        displacement than free-standing column boxes.
        """
        if config is None:
            config = ShakeConfig()

        init_pos, init_quat = self._record_initial_state(box_names)
        timestep = self.engine.model.opt.timestep
        total_duration = config.amplitude_steps * config.duration_per_step_s
        topple_threshold_n: float | None = None

        for step_idx in range(config.amplitude_steps):
            amplitude = (
                config.amplitude_start_n
                if config.amplitude_steps <= 1
                else config.amplitude_start_n
                + (config.amplitude_end_n - config.amplitude_start_n)
                * step_idx
                / (config.amplitude_steps - 1)
            )
            steps_per_duration = int(config.duration_per_step_s / timestep)
            for sim_step in range(steps_per_duration):
                t = sim_step * timestep
                fx = amplitude * math.sin(2 * math.pi * config.frequency_x_hz * t)
                fy = amplitude * math.sin(2 * math.pi * config.frequency_y_hz * t)
                for name in box_names:
                    self.engine.apply_force(name, [fx, fy, 0.0, 0.0, 0.0, 0.0])
                self.engine.step()
            for name in box_names:
                self.engine.apply_force(name, [0.0, 0.0, 0.0, 0.0, 0.0, 0.0])

            # Detect first topple after this amplitude step
            if topple_threshold_n is None:
                positions = self.engine.get_body_positions()
                quaternions = self.engine.get_body_quaternions()
                for name in box_names:
                    pos = positions.get(name, [0.0, 0.0, 0.0])
                    quat = quaternions.get(name, [1.0, 0.0, 0.0, 0.0])
                    if detect_topple(init_pos[name], pos, init_quat[name], quat):
                        topple_threshold_n = amplitude
                        break

        return self._measure_results(
            box_names, init_pos, init_quat, "shake", total_duration, topple_threshold_n
        )

    def _run_single_tilt(
        self,
        box_names: list[str],
        init_pos: dict,
        init_quat: dict,
        max_angle_deg: float,
        duration_s: float,
        axis: str = "x",
    ) -> StabilityResult:
        """Run a single-axis tilt test with gravity restore safety.

        Args:
            axis: "x" for longitudinal tilt, "y" for lateral (cross-direction) tilt.
        """
        timestep = self.engine.model.opt.timestep
        half_steps = int((duration_s / 2) / timestep)
        g = 9.81

        try:
            for i in range(half_steps):
                angle_rad = math.radians(max_angle_deg) * (i / max(half_steps - 1, 1))
                gx = g * math.sin(angle_rad) if axis == "x" else 0.0
                gy = g * math.sin(angle_rad) if axis == "y" else 0.0
                self.engine.set_gravity([gx, gy, -g * math.cos(angle_rad)])
                self.engine.step()

            for _ in range(half_steps):
                self.engine.step()
        finally:
            self.engine.set_gravity([0.0, 0.0, -g])

        return self._measure_results(box_names, init_pos, init_quat, "tilt", duration_s)

    def run_tilt_test(
        self,
        box_names: list[str],
        max_angle_deg: float = 15.0,
        duration_s: float = 3.0,
        axis: str = "both",
    ) -> StabilityResult:
        """Tilt gravity vector to simulate pallet tilt.

        Args:
            axis: "x" for longitudinal only, "y" for lateral only, "both" for worst-case.

        Runs selected axis tilt(s) and returns the worst result if both.
        Default 15° per ISTA-3 transport standard.
        Gravity is always restored via try/finally for safety.
        """
        init_pos, init_quat = self._record_initial_state(box_names)

        if axis == "x":
            return self._run_single_tilt(
                box_names, init_pos, init_quat, max_angle_deg, duration_s, axis="x"
            )
        if axis == "y":
            return self._run_single_tilt(
                box_names, init_pos, init_quat, max_angle_deg, duration_s, axis="y"
            )

        # axis="both": run both, return worst-case
        result_x = self._run_single_tilt(
            box_names, init_pos, init_quat, max_angle_deg, duration_s, axis="x"
        )

        # Re-record initial state before Y-tilt to measure independently.
        # Without this, Y-tilt displacement includes X-tilt residual (bug).
        init_pos_y, init_quat_y = self._record_initial_state(box_names)
        result_y = self._run_single_tilt(
            box_names, init_pos_y, init_quat_y, max_angle_deg, duration_s, axis="y"
        )

        penalty_x = result_x.toppled_count * 5 + result_x.max_displacement_mm
        penalty_y = result_y.toppled_count * 5 + result_y.max_displacement_mm
        return result_y if penalty_y > penalty_x else result_x
