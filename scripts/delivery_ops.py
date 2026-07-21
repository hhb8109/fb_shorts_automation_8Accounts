#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path("D:/fb_shorts_automation_8Accounts")
VIDEO_IDS = [
    "01_short_hook",
    "02_short_reveal",
    "03_short_emotion",
    "04_mid_escalation",
    "05_long_conversion",
    "06_narrated_highlight",
]

if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from storage_profile import get_storage_profile  # noqa: E402


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def safe_filename_text(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", value).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.rstrip(". ")


def display_title_for_filename(drama_folder_name: str) -> str:
    return re.sub(r"^\s*\d+\.\s*", "", drama_folder_name).strip() or drama_folder_name.strip()


def delivery_video_output_name(drama_folder_name: str, sequence: int) -> str:
    title = display_title_for_filename(drama_folder_name)
    if len(title) <= 4:
        base = title
    else:
        words = re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?", title)
        base = " ".join(words[:4]) if words else title
    return f"{safe_filename_text(base)} {sequence}.mp4"


def publish_copy_path(output_root: Path, drama_folder_name: str) -> Path:
    return output_root / "Description" / drama_folder_name / f"{safe_filename_text(drama_folder_name)}_publish_copy.txt"


def parse_csv(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def account_range(start: int | None, end: int | None, count: int | None, accounts: str | None) -> list[str]:
    if accounts:
        result = parse_csv(accounts)
    elif start is not None and end is not None:
        result = [f"account_{i:02d}" for i in range(start, end + 1)]
    elif count is not None:
        result = [f"account_{i:02d}" for i in range(1, count + 1)]
    else:
        raise SystemExit("Pass --accounts, --account-start/--account-end, or --account-count.")
    for account_id in result:
        if not re.fullmatch(r"account_\d{2}", account_id):
            raise SystemExit(f"Invalid account id: {account_id}")
    return result


def summarize_report(path: Path) -> dict[str, Any]:
    data = read_json(path)
    results = data.get("results", [])
    failed_accounts = [
        {
            "account_id": item.get("account_id"),
            "status": item.get("status"),
            "missing_videos": item.get("missing_videos", []),
            "failed_videos": item.get("failed_videos", []),
            "blocking_issues": item.get("blocking_issues", []),
        }
        for item in results
        if item.get("status") not in {"passed", "planned"}
        or item.get("missing_videos")
        or item.get("failed_videos")
        or item.get("blocking_issues")
    ]
    return {
        "status": data.get("status"),
        "report_path": str(path).replace("\\", "/"),
        "drama_folder_name": data.get("drama_folder_name"),
        "account_count": len(data.get("account_ids", [])) or data.get("requested_account_count"),
        "expected_total_videos": data.get("expected_total_videos"),
        "passed_account_count": data.get("passed_account_count"),
        "failed_or_partial_account_count": data.get("failed_or_partial_account_count"),
        "failed_accounts": failed_accounts,
    }


def verify_outputs(
    drama_folder_name: str,
    accounts: list[str],
    storage_profile: str | None,
    video_count: int,
) -> dict[str, Any]:
    profile = get_storage_profile(storage_profile)
    output_root = Path(profile["output_root"])
    missing: list[dict[str, Any]] = []
    existing = 0
    for account_id in accounts:
        folder = output_root / account_id / drama_folder_name
        for sequence in range(1, video_count + 1):
            name = delivery_video_output_name(drama_folder_name, sequence)
            path = folder / name
            if path.exists() and path.stat().st_size > 1_000_000:
                existing += 1
            else:
                missing.append(
                    {
                        "account_id": account_id,
                        "sequence": sequence,
                        "video_id": VIDEO_IDS[sequence - 1] if sequence <= len(VIDEO_IDS) else str(sequence),
                        "path": str(path).replace("\\", "/"),
                    }
                )
    publish_path = publish_copy_path(output_root, drama_folder_name)
    expected = len(accounts) * video_count
    return {
        "status": "passed" if not missing and publish_path.exists() else "partial",
        "storage_profile": profile["name"],
        "drama_folder_name": drama_folder_name,
        "account_count": len(accounts),
        "expected": expected,
        "existing": existing,
        "missing_count": len(missing),
        "missing": missing,
        "publish_copy_path": str(publish_path).replace("\\", "/"),
        "publish_copy_exists": publish_path.exists(),
    }


def recut_plan_from_verify(verify_report: dict[str, Any]) -> dict[str, Any]:
    by_account: dict[str, set[str]] = {}
    for item in verify_report.get("missing", []):
        by_account.setdefault(item["account_id"], set()).add(item["video_id"])
    return {
        "status": "no_missing" if not by_account else "missing_recut_needed",
        "drama_folder_name": verify_report.get("drama_folder_name"),
        "account_video_ids": [
            {"account_id": account_id, "video_ids": sorted(video_ids)}
            for account_id, video_ids in sorted(by_account.items())
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Lightweight delivery summary and filesystem checks.")
    sub = parser.add_subparsers(dest="command", required=True)

    report = sub.add_parser("report-summary", help="Extract compact fields from a delivery JSON report.")
    report.add_argument("--report", required=True)
    report.add_argument("--json-out")

    verify = sub.add_parser("verify-files", help="Check expected delivered MP4 files from the filesystem.")
    verify.add_argument("--drama", required=True)
    verify.add_argument("--accounts")
    verify.add_argument("--account-start", type=int)
    verify.add_argument("--account-end", type=int)
    verify.add_argument("--account-count", type=int)
    verify.add_argument("--video-count", type=int, default=6)
    verify.add_argument("--storage-profile", choices=["d_drive"])
    verify.add_argument("--json-out")

    recut = sub.add_parser("recut-plan", help="Create a compact missing-video recut plan from verify-files output.")
    recut.add_argument("--verify-report", required=True)
    recut.add_argument("--json-out")

    args = parser.parse_args()
    if args.command == "report-summary":
        result = summarize_report(Path(args.report))
    elif args.command == "verify-files":
        accounts = account_range(args.account_start, args.account_end, args.account_count, args.accounts)
        result = verify_outputs(args.drama, accounts, args.storage_profile, args.video_count)
    else:
        result = recut_plan_from_verify(read_json(Path(args.verify_report)))

    if getattr(args, "json_out", None):
        write_json(Path(args.json_out), result)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0 if result.get("status") in {"passed", "no_missing"} else 1


if __name__ == "__main__":
    raise SystemExit(main())




