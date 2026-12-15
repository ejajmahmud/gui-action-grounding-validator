"""Core DPI coordinate normalization, screen safe-zone checks, and z-ordered hitbox grounding."""
import math
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple


VALID_ACTIONS = ("click", "double_click", "right_click", "move", "drag")
VALID_COORD_SPACES = ("logical", "physical")


class GroundingError(Exception):
    """Raised on invalid viewport, target box, or action configuration."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Point2D:
    """2D coordinate point."""

    x: float
    y: float

    def to_dict(self) -> Dict[str, float]:
        return {"x": round(self.x, 2), "y": round(self.y, 2)}


@dataclass(frozen=True)
class ScreenViewport:
    """Display viewport geometry, DPI scaling, and OS safe-zone margins in logical pixels."""

    width: float
    height: float
    dpi_scale: float = 1.0
    origin_x: float = 0.0
    origin_y: float = 0.0
    safe_top: float = 0.0
    safe_bottom: float = 0.0
    safe_left: float = 0.0
    safe_right: float = 0.0

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise GroundingError("INVALID_VIEWPORT", "Viewport width and height must be positive.")
        if self.dpi_scale <= 0:
            raise GroundingError("INVALID_DPI_SCALE", "dpi_scale must be > 0.")
        if self.safe_left + self.safe_right >= self.width or self.safe_top + self.safe_bottom >= self.height:
            raise GroundingError("INVALID_SAFE_ZONE", "Safe-zone margins exceed viewport dimensions.")


@dataclass(frozen=True)
class TargetBox:
    """UI element bounding box in logical viewport pixels."""

    target_id: str
    x: float
    y: float
    width: float
    height: float
    z_index: int = 0
    interactive: bool = True
    label: str = ""

    def __post_init__(self) -> None:
        if not self.target_id or not self.target_id.strip():
            raise GroundingError("EMPTY_TARGET_ID", "target_id cannot be empty.")
        if self.width <= 0 or self.height <= 0:
            raise GroundingError("INVALID_TARGET_BOX", f"Target '{self.target_id}' must have positive size.")

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= (self.x + self.width) and self.y <= py <= (self.y + self.height)

    def edge_margin(self, px: float, py: float) -> float:
        """Signed distance inside box (>=0 inside, <0 outside)."""
        dx = min(px - self.x, (self.x + self.width) - px)
        dy = min(py - self.y, (self.y + self.height) - py)
        if dx >= 0 and dy >= 0:
            return min(dx, dy)
        cx = max(self.x, min(px, self.x + self.width))
        cy = max(self.y, min(py, self.y + self.height))
        return -math.hypot(px - cx, py - cy)

    def center(self) -> Point2D:
        return Point2D(self.x + self.width / 2.0, self.y + self.height / 2.0)


@dataclass(frozen=True)
class GuiAction:
    """Predicted computer-use GUI pointer action."""

    action_type: str
    x: float
    y: float
    end_x: Optional[float] = None
    end_y: Optional[float] = None
    coord_space: str = "logical"
    expected_target_id: Optional[str] = None
    min_drag_distance: float = 4.0

    def __post_init__(self) -> None:
        if self.action_type not in VALID_ACTIONS:
            raise GroundingError("INVALID_ACTION_TYPE", f"Action '{self.action_type}' must be in {VALID_ACTIONS}.")
        if self.coord_space not in VALID_COORD_SPACES:
            raise GroundingError("INVALID_COORD_SPACE", f"coord_space '{self.coord_space}' must be in {VALID_COORD_SPACES}.")
        if self.action_type == "drag" and (self.end_x is None or self.end_y is None):
            raise GroundingError("MISSING_DRAG_END", "Drag actions require end_x and end_y.")


@dataclass(frozen=True)
class GroundingFinding:
    """Diagnostic check result for coordinate grounding."""

    severity: str
    code: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {"severity": self.severity, "code": self.code, "message": self.message}


@dataclass(frozen=True)
class GroundingReport:
    """Complete grounding verification result for a GUI action."""

    is_valid: bool
    logical_point: Point2D
    logical_end_point: Optional[Point2D]
    matched_target_id: Optional[str]
    occluded_by_id: Optional[str]
    edge_margin_px: Optional[float]
    nearest_interactive_id: Optional[str]
    suggested_point: Optional[Point2D]
    findings: Tuple[GroundingFinding, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "logical_point": self.logical_point.to_dict(),
            "logical_end_point": self.logical_end_point.to_dict() if self.logical_end_point else None,
            "matched_target_id": self.matched_target_id,
            "occluded_by_id": self.occluded_by_id,
            "edge_margin_px": round(self.edge_margin_px, 2) if self.edge_margin_px is not None else None,
            "nearest_interactive_id": self.nearest_interactive_id,
            "suggested_point": self.suggested_point.to_dict() if self.suggested_point else None,
            "findings": [f.to_dict() for f in self.findings],
        }


def _to_logical(px: float, py: float, vp: ScreenViewport, space: str) -> Point2D:
    if space == "physical":
        return Point2D((px / vp.dpi_scale) - vp.origin_x, (py / vp.dpi_scale) - vp.origin_y)
    return Point2D(px - vp.origin_x, py - vp.origin_y)


def _check_bounds_and_safe_zone(pt: Point2D, vp: ScreenViewport, label: str) -> List[GroundingFinding]:
    findings: List[GroundingFinding] = []
    if not (0.0 <= pt.x < vp.width and 0.0 <= pt.y < vp.height):
        findings.append(
            GroundingFinding(
                "error",
                "OUT_OF_SCREEN_BOUNDS",
                f"{label} ({pt.x:.1f}, {pt.y:.1f}) lies outside viewport {vp.width}x{vp.height}.",
            )
        )
        return findings
    if (
        pt.x < vp.safe_left
        or pt.x > (vp.width - vp.safe_right)
        or pt.y < vp.safe_top
        or pt.y > (vp.height - vp.safe_bottom)
    ):
        findings.append(
            GroundingFinding(
                "error",
                "SAFE_ZONE_VIOLATION",
                f"{label} ({pt.x:.1f}, {pt.y:.1f}) falls inside reserved OS safe-zone margin.",
            )
        )
    return findings


def validate_gui_action(
    action: GuiAction,
    viewport: ScreenViewport,
    targets: Iterable[TargetBox],
    strict: bool = False,
) -> GroundingReport:
    """Validate a predicted GUI action against DPI space, safe zones, and z-ordered target hitboxes."""
    box_list = list(targets)
    start_pt = _to_logical(action.x, action.y, viewport, action.coord_space)
    end_pt: Optional[Point2D] = None
    findings: List[GroundingFinding] = _check_bounds_and_safe_zone(start_pt, viewport, "Start point")

    if action.action_type == "drag":
        assert action.end_x is not None and action.end_y is not None
        end_pt = _to_logical(action.end_x, action.end_y, viewport, action.coord_space)
        findings.extend(_check_bounds_and_safe_zone(end_pt, viewport, "Drag end point"))
        dist = math.hypot(end_pt.x - start_pt.x, end_pt.y - start_pt.y)
        if dist < action.min_drag_distance:
            findings.append(
                GroundingFinding(
                    "error",
                    "DRAG_DISTANCE_TOO_SMALL",
                    f"Drag distance {dist:.2f}px is below minimum threshold {action.min_drag_distance:.2f}px.",
                )
            )

    # Z-ordered hit resolution (highest z_index wins)
    hits = [b for b in box_list if b.contains(start_pt.x, start_pt.y)]
    hits.sort(key=lambda b: b.z_index, reverse=True)

    matched_id: Optional[str] = None
    occluded_by: Optional[str] = None
    margin: Optional[float] = None

    if hits:
        top_box = hits[0]
        matched_id = top_box.target_id
        margin = top_box.edge_margin(start_pt.x, start_pt.y)
        if not top_box.interactive and action.action_type != "move":
            findings.append(
                GroundingFinding(
                    "error",
                    "NON_INTERACTIVE_TARGET",
                    f"Topmost element '{top_box.target_id}' at ({start_pt.x:.1f}, {start_pt.y:.1f}) is non-interactive.",
                )
            )
        if action.expected_target_id and top_box.target_id != action.expected_target_id:
            if any(b.target_id == action.expected_target_id for b in hits[1:]):
                occluded_by = top_box.target_id
                findings.append(
                    GroundingFinding(
                        "error",
                        "TARGET_OCCLUDED",
                        f"Expected target '{action.expected_target_id}' is occluded by '{top_box.target_id}' (z={top_box.z_index}).",
                    )
                )
            else:
                findings.append(
                    GroundingFinding(
                        "error",
                        "TARGET_MISMATCH",
                        f"Point hits '{top_box.target_id}' instead of expected '{action.expected_target_id}'.",
                    )
                )
        elif margin < 2.0 and action.action_type != "move":
            findings.append(
                GroundingFinding(
                    "warning",
                    "GRAZING_EDGE_HIT",
                    f"Point is only {margin:.2f}px from edge of '{top_box.target_id}'.",
                )
            )
    else:
        if action.action_type != "move":
            findings.append(
                GroundingFinding(
                    "error",
                    "NO_HIT_TARGET",
                    f"Point ({start_pt.x:.1f}, {start_pt.y:.1f}) missed all target bounding boxes.",
                )
            )

    interactive_boxes = [b for b in box_list if b.interactive]
    nearest_id: Optional[str] = None
    suggested: Optional[Point2D] = None
    if interactive_boxes:
        best_box = max(interactive_boxes, key=lambda b: b.edge_margin(start_pt.x, start_pt.y))
        nearest_id = best_box.target_id
        suggested = best_box.center()

    has_errors = any(f.severity == "error" for f in findings)
    if strict and has_errors:
        first = next(f for f in findings if f.severity == "error")
        raise GroundingError(first.code, first.message)

    return GroundingReport(
        is_valid=not has_errors,
        logical_point=start_pt,
        logical_end_point=end_pt,
        matched_target_id=matched_id,
        occluded_by_id=occluded_by,
        edge_margin_px=margin,
        nearest_interactive_id=nearest_id,
        suggested_point=suggested,
        findings=tuple(findings),
    )
