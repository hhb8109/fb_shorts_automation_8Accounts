#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def local_model_root(drama: str) -> Path:
    return ROOT / "ai_assists" / "local_model" / drama


def candidate_slice(drama: str, account: str | None, video: str | None, compact: bool) -> dict[str, Any]:
    path = local_model_root(drama) / "story_publish_candidates.json"
    payload = read_json(path)
    plans = payload.get("video_plan_candidates")
    if not isinstance(plans, list):
        plans = []
    matches = []
    for item in plans:
        if account and item.get("account_id") != account:
            continue
        if video and item.get("video_id") != video:
            continue
        if compact:
            matches.append(
                {
                    "account_id": item.get("account_id"),
                    "video_id": item.get("video_id"),
                    "primary_event": item.get("primary_event"),
                    "main_conflict": item.get("main_conflict"),
                    "account_angle": item.get("account_angle") or item.get("angle"),
                    "hook": item.get("00_3to10s_exclusive_hook_timecode"),
                    "reel_monetization_unit": item.get("reel_monetization_unit"),
                    "segment_count": len(item.get("segments") or []),
                }
            )
        else:
            matches.append(item)
    return {
        "kind": "candidate",
        "drama_folder_name": drama,
        "account_id": account,
        "video_id": video,
        "compact": compact,
        "match_count": len(matches),
        "matches": matches,
    }


def evidence_slice(
    drama: str,
    evidence_ids: list[str],
    episode: str | None,
    start: float | None,
    end: float | None,
    context: int,
) -> dict[str, Any]:
    path = local_model_root(drama) / "subtitle_evidence.jsonl"
    rows: list[dict[str, Any]] = []
    wanted_ids = set(evidence_ids)
    all_rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", errors="replace") as handle:
        for line in handle:
            if line.strip():
                all_rows.append(json.loads(line))
    selected_indexes: set[int] = set()
    for index, row in enumerate(all_rows):
        if wanted_ids and row.get("evidence_id") in wanted_ids:
            selected_indexes.add(index)
            continue
        if episode and str(row.get("episode_id")) != episode:
            continue
        if start is not None and end is not None:
            row_start = float(row.get("local_start_seconds") or 0)
            row_end = float(row.get("local_end_seconds") or 0)
            if row_end >= start and row_start <= end:
                selected_indexes.add(index)
    if context > 0 and selected_indexes:
        expanded = set(selected_indexes)
        for index in list(selected_indexes):
            for offset in range(1, context + 1):
                if index - offset >= 0:
                    expanded.add(index - offset)
                if index + offset < len(all_rows):
                    expanded.add(index + offset)
        selected_indexes = expanded
    for index in sorted(selected_indexes):
        rows.append(all_rows[index])
    return {
        "kind": "evidence",
        "drama_folder_name": drama,
        "match_count": len(rows),
        "records": rows,
    }


def final_evidence_slice(drama: str, account: str, video: str | None) -> dict[str, Any]:
    path = ROOT / "render_jobs" / drama / account / "final_edit_evidence.json"
    payload = read_json(path)
    videos = payload.get("videos")
    if not isinstance(videos, list):
        videos = []
    if video:
        videos = [item for item in videos if item.get("video_id") == video]
    return {
        "kind": "final_evidence",
        "drama_folder_name": drama,
        "account_id": account,
        "video_id": video,
        "match_count": len(videos),
        "videos": videos,
    }


def render_job_slice(drama: str, account: str, video: str | None) -> dict[str, Any]:
    path = ROOT / "render_jobs" / drama / account / "render_job.json"
    payload = read_json(path)
    videos = payload.get("videos")
    if isinstance(videos, list) and video:
        payload = dict(payload)
        payload["videos"] = [item for item in videos if item.get("video_id") == video]
    return {
        "kind": "render_job",
        "drama_folder_name": drama,
        "account_id": account,
        "video_id": video,
        "render_job": payload,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read one formal artifact slice instead of whole production files.")
    parser.add_argument("--drama", required=True)
    parser.add_argument("--kind", required=True, choices=["candidate", "evidence", "final-evidence", "render-job"])
    parser.add_argument("--account")
    parser.add_argument("--video")
    parser.add_argument("--evidence-id", action="append", default=[])
    parser.add_argument("--episode")
    parser.add_argument("--start", type=float)
    parser.add_argument("--end", type=float)
    parser.add_argument("--context", type=int, default=0)
    parser.add_argument("--full", action="store_true", help="For candidates, print full matching object instead of compact summary.")
    args = parser.parse_args()

    if args.kind == "candidate":
        result = candidate_slice(args.drama, args.account, args.video, compact=not args.full)
    elif args.kind == "evidence":
        result = evidence_slice(args.drama, args.evidence_id, args.episode, args.start, args.end, args.context)
    elif args.kind == "final-evidence":
        if not args.account:
            raise SystemExit("--account is required for final-evidence")
        result = final_evidence_slice(args.drama, args.account, args.video)
    else:
        if not args.account:
            raise SystemExit("--account is required for render-job")
        result = render_job_slice(args.drama, args.account, args.video)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
