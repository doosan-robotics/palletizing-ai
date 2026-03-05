"""Entry point for NiceGUI test fixtures (User/Screen).

NiceGUI's pytest plugin requires a main.py at the project root.
Production usage: uv run python scripts/run_app.py
"""

from nicegui import ui

from src.visualization.app import DashboardApp


@ui.page("/")
def index():
    """Root page for the dashboard."""
    app = DashboardApp()
    app.create()


ui.run()
