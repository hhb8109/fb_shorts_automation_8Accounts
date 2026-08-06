#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def local_model_root(drama: str) -> Path:
    return ROOT / "ai_assists" / "local_model" / drama


def compact_hook(item: dict[str, Any]) -> dict[str, Any]:
    hook = item.get("00_3to10s_exclusive_hook_timecode")
    if not isinstance(hook, dict):
        hook = {}
    reel = item.get("reel_monetization_unit")
    if not isinstance(reel, dict):
        reel = {}
    verification = item.get("opening_visual_verification")
    if not isinstance(verification, dict):
        verification = hook.get("opening_visual_verification") if isinstance(hook.get("opening_visual_verification"), dict) else {}
    frames = verification.get("evidence_frames") if isinstance(verification, dict) else None
    if not isinstance(frames, list):
        frames = []
    segments = item.get("segments")
    if not isinstance(segments, list):
        segments = []
    return {
        "hook_candidate_id": f"{item.get('account_id')}:{item.get('video_id')}:hook",
        "account_id": item.get("account_id"),
        "video_id": item.get("video_id"),
        "emotion_unit": reel.get("emotion_unit"),
        "story_family_id": item.get("story_family_id"),
        "primary_event": item.get("primary_event"),
        "main_conflict": item.get("main_conflict"),
        "account_angle": item.get("account_angle") or item.get("angle"),
        "hook_start_seconds": hook.get("start_seconds") or hook.get("local_start_seconds"),
        "hook_end_seconds": hook.get("end_seconds") or hook.get("local_end_seconds"),
        "hook_source_file": hook.get("source_file"),
        "hook_subtitle_or_visual_evidence": hook.get("subtitle_or_visual_evidence") or hook.get("visual_evidence") or hook.get("subtitle_quote"),
        "physical_action_certified": bool(
            hook.get("physical_action_certified")
            or verification.get("physical_action_certified")
            or verification.get("status") == "passed"
        ),
        "opening_visual_frame_count": len(frames),
        "opening_visual_roles": sorted({str(frame.get("role")) for frame in frames if isinstance(frame, dict) and frame.get("role")}),
        "return_to_hook_segment_id": reel.get("return_to_hook_segment_id"),
        "cliffhanger_segment_id": reel.get("cliffhanger_segment_id"),
        "cliffhanger_question": reel.get("cliffhanger_question"),
        "return_beyond_preview_possible": bool(reel.get("return_must_advance_beyond_opening_preview") or reel.get("return_to_hook_segment_id")),
        "segment_count": len(segments),
    }


def build_index(drama: str) -> dict[str, Any]:
    root = local_model_root(drama)
    candidate_path = root / "story_publish_candidates.json"
    payload = read_json(candidate_path)
    plans = payload.get("video_plan_candidates")
    if not isinstance(plans, list):
        plans = []
    records = [compact_hook(item) for item in plans if isinstance(item, dict)]
    return {
        "schema_version": "2026-08-07-token-light-hook-index-v1",
        "drama_folder_name": drama,
        "source_candidate_path": str(candidate_path).replace("\\", "/"),
        "source_candidate_sha256": sha256_file(candidate_path),
        "record_count": len(records),
        "records": records,
    }


def write_jsonl(index: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        header = {key: value for key, value in index.items() if key != "records"}
        handle.write(json.dumps({"type": "header", **header}, ensure_ascii=False) + "\n")
        for record in index["records"]:
            handle.write(json.dumps({"type": "hook_candidate", **record}, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or print compact hook candidate index from formal candidates.")
    parser.add_argument("--drama", required=True)
    parser.add_argument("--write", action="store_true", help="Write hook_candidate_index.jsonl under the local-model drama folder.")
    parser.add_argument("--print", dest="print_index", action="store_true", help="Print compact index JSON.")
    args = parser.parse_args()

    index = build_index(args.drama)
    if args.write:
        write_jsonl(index, local_model_root(args.drama) / "hook_candidate_index.jsonl")
    if args.print_index or not args.write:
        print(json.dumps(index, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
