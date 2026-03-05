"""Comparison report generation with CSV and JSON export."""

import csv
import json
from pathlib import Path

from src.evaluation.scoring import ScoreBreakdown


def generate_report(scores: list[ScoreBreakdown]) -> list[dict]:
    """Generate comparison report as a list of dicts.

    Args:
        scores: List of ScoreBreakdown (typically already ranked).

    Returns:
        List of dicts with human-readable report data.
    """
    report = []
    for i, s in enumerate(scores):
        report.append(
            {
                "rank": i + 1,
                "pattern_name": s.pattern_name,
                "composite_score": round(s.composite_score, 1),
                "stability_score": round(s.stability_score, 1),
                "space_score": round(s.space_score, 1),
                "total_boxes": s.total_boxes,
                "num_layers": s.num_layers,
                "utilization_pct": round(s.utilization * 100, 1),
                "total_toppled": s.total_toppled,
                "max_displacement_mm": round(s.max_displacement_mm, 2),
                "max_rotation_deg": round(s.max_rotation_deg, 2),
                "shake_penalty": round(s.shake_penalty, 1),
                "tilt_penalty": round(s.tilt_penalty, 1),
            }
        )
    return report


def export_json(scores: list[ScoreBreakdown], path: str | Path) -> Path:
    """Export comparison report to JSON file.

    Args:
        scores: Ranked score list.
        path: Output file path.

    Returns:
        Path to written file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    report = generate_report(scores)
    with open(path, "w") as f:
        json.dump({"patterns": report, "count": len(report)}, f, indent=2)
    return path


def export_csv(scores: list[ScoreBreakdown], path: str | Path) -> Path:
    """Export comparison report to CSV file.

    Args:
        scores: Ranked score list.
        path: Output file path.

    Returns:
        Path to written file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    report = generate_report(scores)
    if not report:
        path.write_text("")
        return path

    fieldnames = list(report[0].keys())
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(report)
    return path


def format_summary(scores: list[ScoreBreakdown]) -> str:
    """Format a text summary of pattern comparison results.

    Returns:
        Multi-line string with ranked results.
    """
    if not scores:
        return "No patterns scored."

    lines = ["Pattern Comparison Results", "=" * 40]
    for i, s in enumerate(scores):
        status = "STABLE" if s.total_toppled == 0 else f"{s.total_toppled} TOPPLED"
        lines.append(
            f"#{i + 1} {s.pattern_name}: "
            f"Composite={s.composite_score:.1f} "
            f"(Stability={s.stability_score:.1f}, Space={s.space_score:.1f}) "
            f"[{status}]"
        )
    lines.append("=" * 40)
    best = scores[0]
    lines.append(f"Best: {best.pattern_name} ({best.composite_score:.1f}/100)")
    return "\n".join(lines)
