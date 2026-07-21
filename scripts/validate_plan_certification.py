from __future__ import annotations

import argparse
import json
from pathlib import Path

from formal_plan_schema import certification_is_current, write_json


def csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--accounts", required=True)
    parser.add_argument("--video-ids", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    ok, issues = certification_is_current(plan, csv(args.accounts), csv(args.video_ids))
    result = {"status": "passed" if ok else "failed", "issues": issues}
    if args.json_out:
        write_json(Path(args.json_out), result)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
