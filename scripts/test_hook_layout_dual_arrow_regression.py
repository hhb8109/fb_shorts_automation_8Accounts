#!/usr/bin/env python3
from __future__ import annotations

import json

from deliver_accounts import (
    AccountContext,
    SCREEN_HOOK_FIRE_TRANSFORM_Y,
    SCREEN_HOOK_LINE_1_TRANSFORM_Y,
    SCREEN_HOOK_LINE_2_TRANSFORM_Y,
    build_timeline,
    screen_hook_from_video,
)


EXPECTED_YELLOW_AND_FIRE_Y = -0.6710416667
EXPECTED_WHITE_Y = -0.78125


def close(actual: float, expected: float, tolerance: float = 0.000002) -> bool:
    return abs(float(actual) - float(expected)) <= tolerance


def main() -> int:
    account = AccountContext(
        account_id="account_01",
        account_index=1,
        account_logo_path="fixture-account-logo.png",
        delivery_folder="fixture-delivery",
        draft_root="fixture-drafts",
        render_job_path="fixture-render-job.json",
        visual_variant_seed=1,
    )
    video = {
        "video_id": "01_part1_hook",
        "segments": [
            {
                "source_file": "fixture-source.mp4",
                "local_start_seconds": 0.0,
                "duration_seconds": 30.0,
            }
        ],
        "00_screen_hook": {
            "line_1_text": "YELLOW HOOK",
            "line_2_text": "WHITE HOOK",
        },
        "transition_texts": [],
        "hook_typography": {},
    }

    screen_hook = screen_hook_from_video(video)
    timeline = build_timeline(video, account, 1)
    arrow_by_group = {
        item.get("arrow_group"): item
        for item in timeline.get("arrow_text_track", [])
    }
    sticker_by_group = {
        item.get("arrow_group"): item
        for item in timeline.get("sticker_track", [])
    }
    cover_by_track = {
        item.get("track_name"): item
        for item in timeline.get("cover_title_track", [])
    }

    cases = [
        {
            "name": "yellow_hook_shifted_by_2402_ui_units",
            "ok": close(SCREEN_HOOK_LINE_1_TRANSFORM_Y, EXPECTED_YELLOW_AND_FIRE_Y)
            and close(screen_hook["line_1_transform_y"], EXPECTED_YELLOW_AND_FIRE_Y)
            and close(
                cover_by_track["ScreenHookLine1"]["transform_y"],
                EXPECTED_YELLOW_AND_FIRE_Y,
            ),
        },
        {
            "name": "white_hook_matches_user_calibrated_y_minus_1500",
            "ok": close(SCREEN_HOOK_LINE_2_TRANSFORM_Y, EXPECTED_WHITE_Y)
            and close(screen_hook["line_2_transform_y"], EXPECTED_WHITE_Y)
            and close(
                cover_by_track["ScreenHookLine2"]["transform_y"],
                EXPECTED_WHITE_Y,
            ),
        },
        {
            "name": "fire_uses_same_shift_as_yellow_line",
            "ok": close(SCREEN_HOOK_FIRE_TRANSFORM_Y, EXPECTED_YELLOW_AND_FIRE_Y)
            and close(
                cover_by_track["ScreenHookFire"]["transform_y"],
                EXPECTED_YELLOW_AND_FIRE_Y,
            ),
        },
        {
            "name": "only_pre_ending_arrow_group_exists",
            "ok": set(arrow_by_group) == {"pre_ending"}
            and set(sticker_by_group) == {"pre_ending"}
            and all(item.get("text") == "Full episode" for item in arrow_by_group.values())
            and all(
                item.get("resource_id") == "7317924709851516223"
                for item in sticker_by_group.values()
            ),
        },
        {
            "name": "arrow_group_starts_when_hook_text_disappears_and_runs_to_story_end",
            "ok": close(arrow_by_group["pre_ending"]["target_start_seconds"], 3.0)
            and close(arrow_by_group["pre_ending"]["target_end_seconds"], 30.0)
            and close(sticker_by_group["pre_ending"]["target_start_seconds"], 3.0)
            and close(sticker_by_group["pre_ending"]["target_end_seconds"], 30.0),
        },
    ]
    failed = [case["name"] for case in cases if not case["ok"]]
    result = {
        "status": "passed" if not failed else "failed",
        "failed_cases": failed,
        "cases": cases,
        "calibrated_values": {
            "yellow_hook_transform_y": SCREEN_HOOK_LINE_1_TRANSFORM_Y,
            "white_hook_transform_y": SCREEN_HOOK_LINE_2_TRANSFORM_Y,
            "fire_transform_y": SCREEN_HOOK_FIRE_TRANSFORM_Y,
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
