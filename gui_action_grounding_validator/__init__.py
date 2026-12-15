"""GUI Action Grounding Validator: DPI scaling, safe-zone, and z-ordered hitbox validator."""
from .core import (
    GroundingError,
    GroundingFinding,
    GroundingReport,
    GuiAction,
    Point2D,
    ScreenViewport,
    TargetBox,
    validate_gui_action,
)

__version__ = "0.1.0"
__all__ = [
    "GroundingError",
    "GroundingFinding",
    "GroundingReport",
    "GuiAction",
    "Point2D",
    "ScreenViewport",
    "TargetBox",
    "validate_gui_action",
]
