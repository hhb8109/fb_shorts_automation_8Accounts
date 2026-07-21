#!/usr/bin/env python3
from __future__ import annotations

import json

from deliver_accounts import content_originality_report


def clip(source: str, local_start: float, duration: float, target_start: float) -> dict:
    return {
        "type": "atomic_clip",
        "source_file": source,
        "local_start_seconds": local_start,
        "duration_seconds": duration,
        "target_start_seconds": target_start,
        "target_end_seconds": target_start + duration,
    }


def video(
    clips: list[dict],
    *,
    controlled_reuse: dict | None = None,
) -> dict:
    return {
        "video_id": "01_part1_hook",
        "computed_maintrack_duration_seconds": max(item["target_end_seconds"] for item in clips),
        "controlled_reuse": controlled_reuse or {},
        "timeline": {"main_track": clips},
    }


def job(account_id: str, account_index: int, item: dict) -> dict:
    return {
        "account": {"account_id": account_id, "account_index": account_index},
        "drama": {"drama_folder_name": "fixture"},
        "quality_first_content_policy": {"medium_long_quality_priority": False},
        "videos": [item],
    }


def declared() -> dict:
    return {
        "enabled": True,
        "reason": "Same public conflict is required for story continuity.",
        "base_account_or_video": "account_01:01_part1_hook",
        "differences": [
            "Different context bridge",
            "Different payoff segment",
        ],
    }


def main() -> int:
    base_clips = [
        clip("D:/fixture/EP01.mp4", 10.0, 10.0, 0.0),
        clip("D:/fixture/EP02.mp4", 20.0, 20.0, 10.0),
    ]
    previous = job("account_01", 1, video(base_clips))

    exact = content_originality_report(
        job("account_02", 2, video(base_clips, controlled_reuse=declared())),
        [previous],
    )

    declared_reuse = content_originality_report(
        job(
            "account_02",
            2,
            video(
                [
                    clip("D:/fixture/EP01.mp4", 10.0, 10.0, 0.0),
                    clip("D:/fixture/EP03.mp4", 30.0, 20.0, 10.0),
                ],
                controlled_reuse=declared(),
            ),
        ),
        [previous],
    )

    silent_reuse = content_originality_report(
        job(
            "account_02",
            2,
            video(
                [
                    clip("D:/fixture/EP01.mp4", 10.0, 10.0, 0.0),
                    clip("D:/fixture/EP03.mp4", 30.0, 20.0, 10.0),
                ]
            ),
        ),
        [previous],
    )

    body_overlap_only = content_originality_report(
        job(
            "account_02",
            2,
            video(
                [
                    clip("D:/fixture/EP09.mp4", 0.0, 5.0, 0.0),
                    clip("D:/fixture/EP02.mp4", 20.0, 25.0, 5.0),
                ]
            ),
        ),
        [
            job(
                "account_01",
                1,
                video(
                    [
                        clip("D:/fixture/EP08.mp4", 0.0, 5.0, 0.0),
                        clip("D:/fixture/EP02.mp4", 20.0, 25.0, 5.0),
                    ]
                ),
            )
        ],
    )

    cases = [
        {
            "name": "exact_full_signature_blocks_even_when_declared",
            "ok": exact["status"] == "failed"
            and any("exact_duplicate_full_segment_signature" in issue for issue in exact["blocking_issues"]),
        },
        {
            "name": "declared_opening_reuse_passes_without_forced_scrambling",
            "ok": declared_reuse["status"] == "passed"
            and not declared_reuse["blocking_issues"]
            and declared_reuse["controlled_high_energy_reuse_mode"] is True,
        },
        {
            "name": "silent_opening_reuse_blocks",
            "ok": silent_reuse["status"] == "failed"
            and any("undeclared_opening_reuse" in issue for issue in silent_reuse["blocking_issues"]),
        },
        {
            "name": "high_body_overlap_is_diagnostic_not_standalone_blocker",
            "ok": body_overlap_only["status"] == "passed"
            and body_overlap_only["max_timecode_overlap_rate"] > 0.55
            and not body_overlap_only["blocking_issues"],
        },
    ]
    failed = [case["name"] for case in cases if not case["ok"]]
    result = {
        "status": "passed" if not failed else "failed",
        "failed_cases": failed,
        "cases": cases,
        "reports": {
            "exact": exact,
            "declared_reuse": declared_reuse,
            "silent_reuse": silent_reuse,
            "body_overlap_only": body_overlap_only,
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
