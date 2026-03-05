"""Palletizing AI — Main Dashboard Application.

Usage: uv run python scripts/run_app.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    from dotenv import load_dotenv  # noqa: E402

    load_dotenv()
except ImportError:
    pass

from nicegui import ui  # noqa: E402

from src.visualization.app import DashboardApp  # noqa: E402


def main() -> None:
    """Launch the Palletizing AI dashboard."""
    app = DashboardApp()
    app.create()
    ui.run(title="Palletizing AI", port=8080)


if __name__ in {"__main__", "__mp_main__"}:
    main()
