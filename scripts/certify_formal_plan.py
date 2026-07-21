from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from formal_plan_schema import build_certification, validate_plan_topology, write_json
from plan_preflight_qc import validate_plan
from validate_account_angle_segments import validate as validate_account_angles


def parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def certify(
    path: Path,
    requested_accounts: list[str],
    selected_video_ids: list[str],
    *,
    write: bool,
) -> dict[str, Any]:
    plan = json.loads(path.read_text(encoding="utf-8-sig"))
    topology = validate_plan_topology(plan, requested_accounts, selected_video_ids)
    preflight = validate_plan(path, selected_video_ids, requested_accounts)
    account_angles = validate_account_angles(
        path,
        requested_accounts,
        selected_video_ids,
        strict=True,
    )
    issues = [
        *topology.get("issues", []),
        *[f"preflight:{item.get('video_id')}:{item.get('field')}:{item.get('issue')}" for item in preflight.get("issues", [])],
        *account_angles.get("issues", []),
    ]
    result: dict[str, Any] = {
        "status": "passed" if not issues else "failed",
        "plan_path": str(path).replace("\\", "/"),
        "topology": topology,
        "preflight": {
            "status": preflight.get("status"),
            "issue_count": preflight.get("issue_count", 0),
        },
        "account_angles": {
            "status": account_angles.get("status"),
            "issue_count": account_angles.get("issue_count", 0),
        },
        "issues": issues,
        "written": False,
    }
    if issues or not write:
        return result

    plan["gate_certification"] = build_certification(
        plan,
        requested_accounts,
        selected_video_ids,
        certified_at=datetime.now(timezone.utc).isoformat(),
        checks={
            "plan_topology": "passed",
            "plan_preflight": "passed",
            "account_angle_segments": "passed",
            "four_reel_emotion_gradient": "passed",
            "same_account_body_overlap_max_8_seconds": "passed",
            "source_grounded_cliffhanger": "passed",
        },
    )
    plan["status"] = "ready_for_formal_delivery"
    plan["formal_delivery_eligible"] = True
    write_json(path, plan)
    result["written"] = True
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Certify a formal plan only after deterministic gates pass.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--accounts", required=True)
    parser.add_argument("--video-ids", required=True)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    result = certify(
        Path(args.plan),
        parse_csv(args.accounts),
        parse_csv(args.video_ids),
        write=args.write,
    )
    if args.json_out:
        write_json(Path(args.json_out), result)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
