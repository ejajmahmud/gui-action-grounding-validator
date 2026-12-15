"""Unit tests for gui_action_grounding_validator."""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout

from gui_action_grounding_validator import (
    GroundingError,
    GuiAction,
    ScreenViewport,
    TargetBox,
    validate_gui_action,
)
from gui_action_grounding_validator.cli import main


class TestGuiActionGroundingValidator(unittest.TestCase):
    def test_hidpi_scaling_and_hit_margin(self) -> None:
        vp = ScreenViewport(width=1280, height=720, dpi_scale=2.0, safe_top=24.0, safe_bottom=40.0)
        targets = [TargetBox("submit", x=200, y=150, width=100, height=40, z_index=1)]
        action = GuiAction("click", x=500, y=340, coord_space="physical", expected_target_id="submit")
        rep = validate_gui_action(action, vp, targets)
        self.assertTrue(rep.is_valid)
        self.assertEqual(rep.logical_point.x, 250.0)
        self.assertEqual(rep.logical_point.y, 170.0)
        self.assertEqual(rep.matched_target_id, "submit")
        self.assertEqual(rep.edge_margin_px, 20.0)

    def test_occlusion_safe_zone_and_drag_validation(self) -> None:
        vp = ScreenViewport(width=1000, height=800, safe_top=30.0)
        targets = [
            TargetBox("save_btn", x=100, y=100, width=80, height=30, z_index=1),
            TargetBox("cookie_modal", x=80, y=80, width=200, height=120, z_index=10, interactive=True),
        ]
        rep = validate_gui_action(GuiAction("click", 120, 110, expected_target_id="save_btn"), vp, targets)
        self.assertFalse(rep.is_valid)
        self.assertEqual(rep.occluded_by_id, "cookie_modal")
        self.assertEqual(rep.findings[0].code, "TARGET_OCCLUDED")

        rep_safe = validate_gui_action(GuiAction("click", 120, 10), vp, targets)
        codes = {f.code for f in rep_safe.findings}
        self.assertIn("SAFE_ZONE_VIOLATION", codes)

        drag_rep = validate_gui_action(GuiAction("drag", 120, 110, end_x=121, end_y=110), vp, targets)
        self.assertFalse(drag_rep.is_valid)
        self.assertIn("DRAG_DISTANCE_TOO_SMALL", {f.code for f in drag_rep.findings})

    def test_miss_provides_nearest_fallback_and_strict_raises(self) -> None:
        vp = ScreenViewport(width=800, height=600)
        targets = [TargetBox("ok", x=300, y=200, width=60, height=30)]
        rep = validate_gui_action(GuiAction("click", 50, 50), vp, targets)
        self.assertFalse(rep.is_valid)
        self.assertEqual(rep.nearest_interactive_id, "ok")
        assert rep.suggested_point is not None
        self.assertEqual((rep.suggested_point.x, rep.suggested_point.y), (330.0, 215.0))
        with self.assertRaises(GroundingError):
            validate_gui_action(GuiAction("click", 50, 50), vp, targets, strict=True)

    def test_cli_demo_and_error(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["--demo"])
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["report"]["matched_target_id"], "btn_checkout")

        err = io.StringIO()
        with redirect_stderr(err):
            fail_code = main(["--input-file", "no_such_grounding.json"])
        self.assertEqual(fail_code, 1)


if __name__ == "__main__":
    unittest.main()
