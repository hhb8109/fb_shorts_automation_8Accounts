#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from validate_account_angle_segments import validate


def seg(ep: str, start: float, end: float) -> dict:
    return {
        "episode_id": ep,
        "local_start_seconds": start,
        "local_end_seconds": end,
        "reason": "humiliation counterattack fight back evidence",
    }


def video(account: str, *, declared: bool) -> dict:
    item = {
        "video_id": "short_001",
        "angle": ("heroine_humiliation_counterattack" if account == "account_01" else "male_regret_truth_discovery"),
        "account_angle_evidence": {
            "subtitle_or_visual_evidence": ("humiliation counterattack fight back" if account == "account_01" else "regret truth discover too late"),
            "why_this_segment_matches_account_angle": ("humiliation counterattack fight back" if account == "account_01" else "regret truth discover too late"),
        },
        "segments": [seg("EP01", 0, 30), seg("EP02", 0, 20)],
    }
    if declared:
        item["controlled_reuse"] = {
            "enabled": True,
            "reason": "Same conflict chain needed for eight-account completion.",
            "base_account_or_video": "account_01:short_001",
            "differences": "different hook text and angle emphasis",
        }
    if account == "account_01":
        return item
    item["variant_id"] = account
    item["intended_account_ids"] = [account]
    return item


def run_case(declared: bool) -> dict:
    plan = {
        "videos": [
            {**video("account_01", declared=declared), "approved_account_variants": [video("account_02", declared=declared)]}
        ]
    }
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "plan.json"
        path.write_text(json.dumps(plan), encoding="utf-8")
        return validate(path, ["account_01", "account_02"], ["short_001"], strict=True)


def main() -> int:
    declared = run_case(True)
    silent = run_case(False)
    ok = (
        declared["status"] == "passed"
        and declared["warning_count"] >= 1
        and silent["status"] == "failed"
        and any("controlled_reuse_missing" in issue for issue in silent["issues"])
    )
    result = {"status": "passed" if ok else "failed", "declared": declared, "silent": silent}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
