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


def sha256_file(path: Path) -> str | None:
    if not path.exists():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def local_model_root(drama: str) -> Path:
    return ROOT / "ai_assists" / "local_model" / drama


def status_from_report(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"exists": False, "status": "missing", "issues": []}
    try:
        payload = read_json(path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"exists": True, "status": "unreadable", "issues": [str(exc)]}
    status = payload.get("status")
    if status is None and "failed_draft_count" in payload:
        status = "passed" if int(payload.get("failed_draft_count") or 0) == 0 else "failed"
    issues: list[str] = []
    for key in ("blocking_issues", "issues", "errors"):
        value = payload.get(key)
        if isinstance(value, list):
            issues.extend(str(item) for item in value[:20])
    return {
        "exists": True,
        "status": str(status or "unknown"),
        "issues": issues[:20],
    }


def summarize_candidates(drama: str) -> dict[str, Any]:
    base = local_model_root(drama)
    candidate_path = base / "story_publish_candidates.json"
    evidence_path = base / "subtitle_evidence.jsonl"
    allocation_path = base / "allocation_manifest.json"
    result: dict[str, Any] = {
        "local_model_dir": str(base).replace("\\", "/"),
        "candidate_exists": candidate_path.exists(),
        "candidate_sha256": sha256_file(candidate_path),
        "subtitle_evidence_exists": evidence_path.exists(),
        "subtitle_evidence_sha256": sha256_file(evidence_path),
        "allocation_manifest_exists": allocation_path.exists(),
        "allocation_manifest_sha256": sha256_file(allocation_path),
    }
    if evidence_path.exists():
        with evidence_path.open("r", encoding="utf-8-sig", errors="replace") as handle:
            result["subtitle_evidence_record_count"] = sum(1 for line in handle if line.strip())
    if not candidate_path.exists():
        return result
    try:
        payload = read_json(candidate_path)
    except (OSError, json.JSONDecodeError) as exc:
        result["candidate_read_error"] = str(exc)
        return result
    plans = payload.get("video_plan_candidates")
    if not isinstance(plans, list):
        plans = []
    result.update(
        {
            "pipeline_version": payload.get("pipeline_version"),
            "selection_input_type": payload.get("selection_input_type"),
            "selection_input_sha256": payload.get("selection_input_sha256"),
            "candidate_copy_status": payload.get("candidate_copy_status"),
            "candidate_count": len(plans),
            "video_ids": sorted({str(item.get("video_id")) for item in plans if item.get("video_id")}),
            "account_ids": sorted({str(item.get("account_id")) for item in plans if item.get("account_id")}),
        }
    )
    return result


def summarize_artifacts(drama: str, accounts: list[str], videos: list[str]) -> dict[str, Any]:
    render_root = ROOT / "render_jobs" / drama
    qa_root = ROOT / "qa_reports" / drama
    if not accounts and render_root.exists():
        accounts = sorted(path.name for path in render_root.iterdir() if path.is_dir())
    account_rows: list[dict[str, Any]] = []
    for account in accounts:
        render_dir = render_root / account
        qa_dir = qa_root / account
        row: dict[str, Any] = {
            "account_id": account,
            "render_job_exists": (render_dir / "render_job.json").exists(),
            "final_edit_evidence_exists": (render_dir / "final_edit_evidence.json").exists(),
            "final_qa": status_from_report(qa_dir / "final_delivery_qa_report.json"),
            "originality_qa": status_from_report(qa_dir / "originality_qa_report.json"),
            "draft_cleanup": status_from_report(qa_dir / "jianying_draft_cleanup_report.json"),
        }
        if videos:
            row["requested_video_ids"] = videos
        account_rows.append(row)
    return {"accounts": account_rows}


def latest_drama_from_candidates() -> str | None:
    base = ROOT / "ai_assists" / "local_model"
    if not base.exists():
        return None
    candidates = [path for path in base.iterdir() if (path / "story_publish_candidates.json").exists()]
    if not candidates:
        return None
    candidates.sort(key=lambda path: (path / "story_publish_candidates.json").stat().st_mtime, reverse=True)
    return candidates[0].name


def build_state(drama: str, accounts: list[str], videos: list[str]) -> dict[str, Any]:
    contract_path = ROOT / "configs" / "formal_production_contract.json"
    contract = read_json(contract_path)
    return {
        "status": "ok",
        "view": "summary",
        "token_policy": "compact_state_only; use slice tools for large objects",
        "project_root": str(ROOT).replace("\\", "/"),
        "drama_folder_name": drama,
        "requested_accounts": accounts,
        "requested_video_ids": videos,
        "contract": {
            "version": contract.get("version"),
            "status": contract.get("status"),
            "sha256": sha256_file(contract_path),
            "production_format_unchanged": True,
        },
        "local_model": summarize_candidates(drama),
        "artifacts": summarize_artifacts(drama, accounts, videos),
        "next_reads": {
            "candidate_slice": "scripts/formal_read_slice.py --kind candidate",
            "evidence_slice": "scripts/formal_read_slice.py --kind evidence",
            "qa_failures": "scripts/formal_read_qa_failures.py",
            "hook_index": "scripts/formal_hook_index.py --print",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Read compact formal production state without loading large artifacts.")
    parser.add_argument("--drama", help="Drama folder name. Defaults to latest local-model candidate.")
    parser.add_argument("--accounts", help="Comma-separated account ids.")
    parser.add_argument("--videos", help="Comma-separated video ids.")
    args = parser.parse_args()

    drama = args.drama or latest_drama_from_candidates()
    if not drama:
        raise SystemExit("No drama specified and no local-model candidates found.")
    state = build_state(drama, split_csv(args.accounts), split_csv(args.videos))
    print(json.dumps(state, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
