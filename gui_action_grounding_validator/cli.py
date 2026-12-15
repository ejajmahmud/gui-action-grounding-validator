"""CLI entrypoint for gui-action-grounding-validator."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .core import GroundingError, GuiAction, ScreenViewport, TargetBox, validate_gui_action


DEMO_PAYLOAD: Dict[str, Any] = {
    "viewport": {"width": 1440, "height": 900, "dpi_scale": 2.0, "safe_top": 28, "safe_bottom": 48},
    "action": {
        "action_type": "click",
        "x": 1000,
        "y": 640,
        "coord_space": "physical",
        "expected_target_id": "btn_checkout",
    },
    "targets": [
        {"target_id": "btn_checkout", "x": 450, "y": 300, "width": 120, "height": 44, "z_index": 1, "interactive": True},
        {"target_id": "btn_cancel", "x": 300, "y": 300, "width": 100, "height": 44, "z_index": 1, "interactive": True},
    ],
}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="gui-action-grounding-validator",
        description="Validate predicted GUI click/drag coordinates against hitboxes, DPI scale, and safe zones.",
    )
    parser.add_argument("--input-file", default=None, help="JSON file with viewport, action, and targets")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 on validation errors")
    parser.add_argument("--demo", action="store_true", help="Run built-in HiDPI GUI grounding demo")
    args = parser.parse_args(argv)

    try:
        payload = json.loads(Path(args.input_file).read_text(encoding="utf-8")) if args.input_file else DEMO_PAYLOAD
        vp = ScreenViewport(**payload["viewport"])
        action = GuiAction(**payload["action"])
        targets = [TargetBox(**t) for t in payload.get("targets", [])]
        report = validate_gui_action(action, vp, targets, strict=args.strict)
        print(json.dumps({"status": "ok" if report.is_valid else "invalid", "report": report.to_dict()}, indent=2))
        return 0 if report.is_valid else 1
    except (GroundingError, KeyError, TypeError, ValueError, OSError) as exc:
        code = getattr(exc, "code", "CLI_ERROR")
        print(json.dumps({"status": "error", "code": code, "message": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
