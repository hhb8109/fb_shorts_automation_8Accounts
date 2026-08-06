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


def compact_issues(payload: dict[str, Any], max_issues: int) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    for key in ("blocking_issues", "issues", "errors", "warnings"):
        value = payload.get(key)
        if not isinstance(value, list):
            continue
        for item in value:
            issues.append({"field": key, "issue": str(item)})
            if len(issues) >= max_issues:
                return issues
    validation = payload.get("publish_copy_structure_validation")
    if isinstance(validation, dict) and validation.get("status") not in {None, "passed"}:
        for item in validation.get("issues") or validation.get("blocking_issues") or []:
            issues.append({"field": "publish_copy_structure_validation", "issue": str(item)})
            if len(issues) >= max_issues:
                return issues
    return issues


def read_report(path: Path, max_issues: int) -> dict[str, Any]:
    if not path.exists():
        return {"path": str(path).replace("\\", "/"), "status": "missing", "issues": []}
    try:
        payload = read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"path": str(path).replace("\\", "/"), "status": "unreadable", "issues": [{"field": "file", "issue": str(exc)}]}
    status = payload.get("status")
    if status is None and "failed_draft_count" in payload:
        status = "passed" if int(payload.get("failed_draft_count") or 0) == 0 else "failed"
    return {
        "path": str(path).replace("\\", "/"),
        "status": str(status or "unknown"),
        "issues": compact_issues(payload, max_issues),
    }


def latest_drama() -> str | None:
    base = ROOT / "qa_reports"
    if not base.exists():
        return None
    candidates = [path for path in base.iterdir() if path.is_dir()]
    if not candidates:
        return None
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    return candidates[0].name


def main() -> None:
    parser = argparse.ArgumentParser(description="Read compact failed QA state for a drama/account scope.")
    parser.add_argument("--drama", help="Drama folder name. Defaults to latest qa_reports drama.")
    parser.add_argument("--accounts", help="Comma-separated account ids. Defaults to all account dirs.")
    parser.add_argument("--include-passed", action="store_true")
    parser.add_argument("--max-issues", type=int, default=12)
    args = parser.parse_args()

    drama = args.drama or latest_drama()
    if not drama:
        raise SystemExit("No drama specified and no qa_reports drama found.")
    qa_root = ROOT / "qa_reports" / drama
    accounts = split_csv(args.accounts)
    if not accounts and qa_root.exists():
        accounts = sorted(path.name for path in qa_root.iterdir() if path.is_dir() and path.name.startswith("account_"))

    reports: list[dict[str, Any]] = []
    for account in accounts:
        for name in ("final_delivery_qa_report.json", "originality_qa_report.json", "jianying_draft_cleanup_report.json", "selection_report.json"):
            report = read_report(qa_root / account / name, args.max_issues)
            if args.include_passed or report["status"] != "passed" or report["issues"]:
                report.update({"account_id": account, "report_name": name})
                reports.append(report)

    print(
        json.dumps(
            {
                "status": "ok",
                "drama_folder_name": drama,
                "failed_only": not args.include_passed,
                "report_count": len(reports),
                "reports": reports,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
