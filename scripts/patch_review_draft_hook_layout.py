#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


YELLOW_AND_FIRE_Y = -0.6710416666666666
WHITE_Y = -0.78125
LEGACY_POST_HOOK_START_US = 3_000_000
LEGACY_POST_HOOK_DURATION_US = 3_000_000


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Patch an existing Jianying review draft with calibrated hook Y values and remove the retired post-hook arrow group."
    )
    parser.add_argument("draft_dir")
    parser.add_argument("--report")
    args = parser.parse_args()

    draft_dir = Path(args.draft_dir)
    draft_path = draft_dir / "draft_info.json"
    payload = json.loads(draft_path.read_text(encoding="utf-8-sig"))
    tracks = {str(track.get("name", "")): track for track in payload.get("tracks", [])}
    issues: list[str] = []

    expected_hook_y = {
        "ScreenHookLine1": YELLOW_AND_FIRE_Y,
        "ScreenHookLine2": WHITE_Y,
        "ScreenHookFire": YELLOW_AND_FIRE_Y,
    }
    for track_name, y_value in expected_hook_y.items():
        track = tracks.get(track_name)
        if not track or len(track.get("segments", [])) != 1:
            issues.append(f"{track_name}:missing_or_not_single_segment")
            continue
        track["segments"][0]["clip"]["transform"]["y"] = y_value

    for track_name in ("ArrowText", "Stickers"):
        track = tracks.get(track_name)
        if not track or not track.get("segments"):
            issues.append(f"{track_name}:missing_source_segment")
            continue
        segments = track["segments"]
        retained = [
            segment
            for segment in segments
            if not (
                int(segment.get("target_timerange", {}).get("start", -1))
                == LEGACY_POST_HOOK_START_US
                and int(segment.get("target_timerange", {}).get("duration", -1))
                == LEGACY_POST_HOOK_DURATION_US
                and len(segments) > 1
            )
        ]
        if not retained:
            issues.append(f"{track_name}:pre_ending_segment_missing_after_legacy_cleanup")
            continue
        track["segments"] = sorted(
            retained,
            key=lambda item: int(item.get("target_timerange", {}).get("start", 0)),
        )

    if not issues:
        temporary_path = draft_path.with_suffix(".json.codex_tmp")
        temporary_path.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        temporary_path.replace(draft_path)

    validation = {
        "status": "passed" if not issues else "failed",
        "draft_dir": str(draft_dir),
        "issues": issues,
        "hook_tracks": {
            name: tracks.get(name, {}).get("segments", [{}])[0]
            .get("clip", {})
            .get("transform", {})
            .get("y")
            for name in expected_hook_y
        },
        "arrow_tracks": {
            name: [
                {
                    "start": segment.get("target_timerange", {}).get("start"),
                    "duration": segment.get("target_timerange", {}).get("duration"),
                    "material_id": segment.get("material_id"),
                }
                for segment in tracks.get(name, {}).get("segments", [])
            ]
            for name in ("ArrowText", "Stickers")
        },
    }
    report_text = json.dumps(validation, ensure_ascii=False, indent=2)
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report_text + "\n", encoding="utf-8")
    print(report_text)
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
