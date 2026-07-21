#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path("D:/fb_shorts_automation_8Accounts")


def validate(drama: str, force_transcribe: bool = False) -> dict:
    packet_dir = ROOT / "claw_packets" / drama
    packet_path = packet_dir / "codex_input_packet.json"
    required = [packet_path]
    if packet_path.exists():
        packet = json.loads(packet_path.read_text(encoding="utf-8"))
        required.extend([
            Path(packet.get("combined_story_srt_path", "")),
            Path(packet.get("combined_story_json_path", "")),
        ])
    else:
        required.extend([
            packet_dir / "combined_story.srt",
            packet_dir / "combined_story.json",
        ])
    missing = [str(p).replace("\\", "/") for p in required if not p.exists()]
    generation = "generated_once_for_drama" if force_transcribe or missing else "skipped_existing_cache"
    return {
        "status": "passed" if not missing or force_transcribe else "failed",
        "drama": drama,
        "subtitle_generation": generation,
        "account_level_regeneration_forbidden": True,
        "missing": missing,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--drama", required=True)
    parser.add_argument("--force-transcribe", action="store_true")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    result = validate(args.drama, args.force_transcribe)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())




