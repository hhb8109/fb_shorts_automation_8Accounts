#!/usr/bin/env python3
from __future__ import annotations

import json

from deliver_accounts import (
    AccountContext,
    DRAMA_TITLE_COLOR,
    DRAMA_TITLE_FONT_SIZE,
    DRAMA_TITLE_MAX_LINES,
    DRAMA_TITLE_TRACK_NAME,
    DRAMA_TITLE_TRANSFORM_X,
    DRAMA_TITLE_TRANSFORM_Y,
    build_timeline,
    clean_drama_title,
    drama_title_display_units,
    drama_title_from_context,
    drama_title_layout,
)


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
        "drama_title_source": "4.Her Long Way Home",
    }
    timeline = build_timeline(video, account, 1)
    title_items = [
        item
        for item in timeline.get("cover_title_track", [])
        if item.get("track_name") == DRAMA_TITLE_TRACK_NAME
    ]
    title_item = title_items[0] if title_items else {}
    long_english = (
        "The Billionaire Who Lost Everything Came Back to Protect "
        "the Woman He Betrayed"
    )
    long_layout = drama_title_layout(long_english)
    cjk_layout = drama_title_layout(
        "第十二号豪门继承人回到故乡以后发现所有亲人都隐瞒了同一个秘密"
    )
    cases = [
        {
            "name": "numbered_folder_prefix_is_removed",
            "ok": clean_drama_title("4.Her Long Way Home") == "Her Long Way Home"
            and clean_drama_title("003 - A Second Chance") == "A Second Chance"
            and clean_drama_title("[12] Hidden Heiress") == "Hidden Heiress"
            and clean_drama_title("No. 8: The Last Promise") == "The Last Promise",
        },
        {
            "name": "known_file_extension_is_removed_without_destroying_dotted_folder_title",
            "ok": clean_drama_title("4.Her Long Way Home") == "Her Long Way Home"
            and clean_drama_title("9.Final Promise.mp4") == "Final Promise",
        },
        {
            "name": "context_title_priority_is_stable",
            "ok": drama_title_from_context(
                {
                    "title": "Explicit Title",
                    "drama_name": "Fallback Name",
                    "drama_folder_name": "1.Folder Name",
                }
            )
            == "Explicit Title",
        },
        {
            "name": "short_title_keeps_calibrated_single_line_style",
            "ok": len(title_items) == 1
            and title_item.get("text") == "Her Long Way Home"
            and title_item.get("font_size") == DRAMA_TITLE_FONT_SIZE
            and title_item.get("transform_x") == DRAMA_TITLE_TRANSFORM_X
            and title_item.get("transform_y") == DRAMA_TITLE_TRANSFORM_Y
            and title_item.get("target_start_seconds") == 0.0
            and title_item.get("duration_seconds") == 32.57
            and DRAMA_TITLE_COLOR == "#FE5252",
        },
        {
            "name": "long_english_title_wraps_without_horizontal_overflow",
            "ok": 2 <= long_layout["line_count"] <= DRAMA_TITLE_MAX_LINES
            and all(
                drama_title_display_units(line) <= long_layout["max_line_units"]
                for line in long_layout["text"].splitlines()
            ),
        },
        {
            "name": "cjk_title_wraps_without_horizontal_overflow",
            "ok": 2 <= cjk_layout["line_count"] <= DRAMA_TITLE_MAX_LINES
            and all(
                drama_title_display_units(line) <= cjk_layout["max_line_units"]
                for line in cjk_layout["text"].splitlines()
            ),
        },
    ]
    failed = [case["name"] for case in cases if not case["ok"]]
    result = {
        "status": "passed" if not failed else "failed",
        "failed_cases": failed,
        "cases": cases,
        "short_title_item": title_item,
        "long_english_layout": long_layout,
        "cjk_layout": cjk_layout,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
