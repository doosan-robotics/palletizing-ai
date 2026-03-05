"""
Pipeline state tracker for palletizing-ai.

Reference: nvidia-doosan-umanoide/pipeline/state_tracker.py
Adaptation level: Copy (logic unchanged, stage names updated).
"""

import json
import time
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class StageLog:
    stage: str  # "analyze", "generate", "simulate", "explain"
    approach: str
    status: str = "pending"
    start_time: float = 0.0
    end_time: float = 0.0
    error: str = ""

    @property
    def duration_s(self) -> float:
        if self.end_time > 0 and self.start_time > 0:
            return self.end_time - self.start_time
        return 0.0


class PipelineStateTracker:
    def __init__(self, output_dir: str = "data/results"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.scenario_name: str = ""
        self.stages: list[StageLog] = []
        self._current_stage: StageLog | None = None

    def start_scenario(self, scenario_name: str) -> None:
        self.scenario_name = scenario_name
        self.stages = []
        self._current_stage = None

    def start_stage(self, stage: str, approach: str) -> None:
        log = StageLog(stage=stage, approach=approach, status="running", start_time=time.time())
        self.stages.append(log)
        self._current_stage = log

    def complete_stage(self) -> None:
        if self._current_stage:
            self._current_stage.status = "completed"
            self._current_stage.end_time = time.time()
            self._current_stage = None

    def fail_stage(self, error: str) -> None:
        if self._current_stage:
            self._current_stage.status = "failed"
            self._current_stage.end_time = time.time()
            self._current_stage.error = error
            self._current_stage = None

    def get_progress(self) -> dict:
        completed = sum(1 for s in self.stages if s.status == "completed")
        failed = sum(1 for s in self.stages if s.status == "failed")
        total = len(self.stages)
        return {
            "scenario": self.scenario_name,
            "total_stages": total,
            "completed": completed,
            "failed": failed,
            "running": 1 if self._current_stage else 0,
            "stages": [asdict(s) for s in self.stages],
        }

    def save_state(self) -> Path:
        path = self.output_dir / f"{self.scenario_name}_state.json"
        with open(path, "w") as f:
            json.dump(self.get_progress(), f, indent=2)
        return path

    def load_state(self, scenario_name: str) -> dict | None:
        path = self.output_dir / f"{scenario_name}_state.json"
        if path.exists():
            with open(path) as f:
                return json.load(f)
        return None

    def get_last_completed_stage(self) -> str | None:
        for stage in reversed(self.stages):
            if stage.status == "completed":
                return stage.stage
        return None
