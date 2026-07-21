#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from validate_candidate_core import validate as _validate


def validate(path: Path, accounts: list[str], requested_video_ids: list[str] | None = None) -> dict:
    result = _validate(path, accounts, requested_video_ids)
    result["selection_authority"] = "local_model"
    result["validator"] = "validate_local_candidates"
    result["path"] = str(path).replace("\\", "/")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True)
    parser.add_argument("--accounts", required=True)
    parser.add_argument("--video-ids", default="")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    accounts = [item.strip() for item in args.accounts.split(",") if item.strip()]
    video_ids = [item.strip() for item in args.video_ids.split(",") if item.strip()] or None
    result = validate(Path(args.path), accounts, video_ids)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
