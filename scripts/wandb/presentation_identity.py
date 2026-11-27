"""Display identity only. No run creation, logging, training or evidence mutation."""

from datetime import date

PROJECT_SLUG = "foody-intelligence-aip491"
WORKSPACE_TITLE = "Foody Intelligence — Experiment Dashboard"
REPORT_TITLE = "Foody Intelligence — AI Experiments & Model Evaluation"
PRESENTATION_DISPLAY_NAME = "foody-experiment-summary-20261125"


def presentation_run_name(day=None):
    """Names for future, explicitly authorized presentation runs."""
    stamp = (day or date.today()).strftime("%Y%m%d")
    return f"foody-experiment-summary-{stamp}"
