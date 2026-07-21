#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from delivery_registry import new_drama_names
from production_incidents import record_incident
from production_contract import (
    formal_video_sort_key,
    generate_short_video_ids,
    is_formal_video_id,
)


ROOT = Path(__file__).resolve().parents[1]
SKILL_PYTHON = Path(r"C:/Users/39066/.openclaw/skills/jianying-editor-skill/.venv/Scripts/python.exe")
STATE_PATH = ROOT / "qa_reports" / "production_queue_state.json"

DEFAULT_QUEUE_VIDEO_ORDER = generate_short_video_ids(3)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def account_ids_from_args(accounts: str | None, account_count: int | None) -> list[str]:
    if accounts:
        result = [item.strip() for item in accounts.split(",") if item.strip()]
    else:
        count = account_count or 8
        if not (1 <= count <= 8):
            raise SystemExit("--account-count must be 1-8 for this 8-account experiment.")
        result = [f"account_{index:02d}" for index in range(1, count + 1)]
    for account_id in result:
        if account_id not in {f"account_{index:02d}" for index in range(1, 9)}:
            raise SystemExit(f"Unsupported account for this project: {account_id}")
    return result


def video_ids_from_args(video_ids: str | None, short_count: int | None) -> list[str]:
    if video_ids:
        result = [item.strip() for item in video_ids.split(",") if item.strip()]
    elif short_count is not None:
        result = generate_short_video_ids(short_count)
    else:
        raise SystemExit("Provide --video-ids or --short-count; 04 and 05 are on-demand only.")
    unknown = [item for item in result if not is_formal_video_id(item)]
    if unknown:
        raise SystemExit(f"Unknown video ids: {unknown}")
    return sorted(dict.fromkeys(result), key=formal_video_sort_key)


def task_id(drama: str, video_id: str, accounts: list[str]) -> str:
    return f"{drama}__{video_id}__{accounts[0]}_{accounts[-1]}_{len(accounts)}accounts"


def load_state() -> dict[str, Any]:
    state = read_json(STATE_PATH, {"version": "2026-07-11", "tasks": []})
    if not isinstance(state, dict):
        state = {"version": "2026-07-11", "tasks": []}
    if not isinstance(state.get("tasks"), list):
        state["tasks"] = []
    return state


def task_index(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for item in state.get("tasks", []):
        if isinstance(item, dict) and item.get("task_id"):
            rows[str(item["task_id"])] = item
    return rows


def ensure_task(state: dict[str, Any], drama: str, video_id: str, accounts: list[str]) -> dict[str, Any]:
    tid = task_id(drama, video_id, accounts)
    rows = task_index(state)
    if tid in rows:
        return rows[tid]
    row = {
        "task_id": tid,
        "drama_folder_name": drama,
        "video_ids": [video_id],
        "accounts": accounts,
        "status": "pending",
        "attempts": 0,
        "last_error": "",
        "last_plan_report": "",
        "last_execute_report": "",
        "created_at": now_iso(),
        "started_at": "",
        "finished_at": "",
    }
    state["tasks"].append(row)
    return row


def run_deliver(drama: str, accounts: list[str], video_id: str, mode: str, json_out: Path) -> dict[str, Any]:
    cmd = [
        str(SKILL_PYTHON),
        str(ROOT / "scripts" / "deliver_accounts.py"),
        "--drama", drama,
        "--accounts", ",".join(accounts),
        "--video-ids", video_id,
        "--storage-profile", "d_drive",
        "--json-out", str(json_out),
    ]
    if mode == "plan-only":
        cmd.append("--plan-only")
    elif mode == "execute":
        cmd.append("--execute")
    else:
        raise ValueError(mode)
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = read_json(json_out, {})
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "json_out": str(json_out).replace("\\", "/"),
        "report": report,
    }


def report_ok(result: dict[str, Any]) -> bool:
    report = result.get("report") if isinstance(result.get("report"), dict) else {}
    if result.get("returncode") != 0 or report.get("status") != "passed":
        return False
    for item in report.get("results", []) or []:
        if isinstance(item, dict) and item.get("blocking_issues"):
            return False
    return True


def run_final_copy_reconciliation(drama: str, accounts: list[str], video_id: str) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for account_id in accounts:
        evidence = ROOT / "render_jobs" / drama / account_id / "final_edit_evidence.json"
        out = ROOT / "render_jobs" / drama / account_id / "final_publish_copy.json"
        cmd = [
            str(SKILL_PYTHON),
            str(ROOT / "scripts" / "local_final_copy_reconcile.py"),
            "--drama", drama,
            "--account", account_id,
            "--evidence", str(evidence),
            "--json-out", str(out),
        ]
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
        row = {
            "account_id": account_id,
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "evidence": str(evidence).replace("\\", "/"),
            "json_out": str(out).replace("\\", "/"),
        }
        rows.append(row)
        if proc.returncode != 0:
            record_incident(
                error_code="COPY_VIDEO_MISMATCH",
                stage="local_final_copy_reconciliation",
                drama=drama,
                account_id=account_id,
                video_id=video_id,
                symptom=(proc.stderr or proc.stdout or "final copy reconciliation failed")[:2000],
            )
    return {
        "status": "passed" if rows and all(item["returncode"] == 0 for item in rows) else "failed",
        "rows": rows,
    }


def run_formal_stability_gate(drama: str, accounts: list[str], video_id: str) -> dict[str, Any]:
    plan = ROOT / "codex_plans" / drama / "codex_final_reel_plan.clean.json"
    cmd = [
        str(SKILL_PYTHON),
        str(ROOT / "scripts" / "formal_stability_gate.py"),
        "--plan", str(plan),
        "--accounts", ",".join(accounts),
        "--video-ids", video_id,
        "--strict-account-angle",
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"status": "passed" if proc.returncode == 0 else "failed", "returncode": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}


def main() -> int:
    global STATE_PATH
    parser = argparse.ArgumentParser(description="Queue orchestrator: user-level automation with internal small production batches.")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--all-new-dramas", action="store_true")
    scope.add_argument("--drama")
    parser.add_argument("--accounts", help="Comma-separated account ids. Omit for default account_01-account_08.")
    parser.add_argument("--account-count", type=int, help="Default is 8 when --accounts is omitted.")
    parser.add_argument("--video-ids", help="Comma-separated short_NNN ids and/or optional 04/05 ids.")
    parser.add_argument("--short-count", type=int, help="Queue short_001 through short_NNN.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    parser.add_argument("--resume", action="store_true", help="Skip tasks already marked passed.")
    parser.add_argument("--retry-failed", action="store_true", help="Run only tasks currently marked failed/blocked.")
    parser.add_argument("--state-path", default=str(STATE_PATH))
    parser.add_argument("--json-out", default=str(ROOT / "qa_reports" / "production_queue_summary.json"))
    args = parser.parse_args()

    STATE_PATH = Path(args.state_path)
    accounts = account_ids_from_args(args.accounts, args.account_count)
    video_ids = video_ids_from_args(args.video_ids, args.short_count)
    dramas = new_drama_names() if args.all_new_dramas else [str(args.drama)]
    state = load_state()

    planned_tasks: list[dict[str, Any]] = []
    for drama in dramas:
        for video_id in video_ids:
            planned_tasks.append(ensure_task(state, drama, video_id, accounts))
    write_json(STATE_PATH, state)

    summary_rows: list[dict[str, Any]] = []
    for row in planned_tasks:
        if args.resume:
            if args.plan_only and row.get("status") in {"plan_only_passed", "passed"}:
                summary_rows.append({"task_id": row["task_id"], "status": "skipped_passed"})
                continue
            if args.execute and row.get("status") == "passed" and row.get("last_execute_report"):
                summary_rows.append({"task_id": row["task_id"], "status": "skipped_passed"})
                continue
        if args.retry_failed and row.get("status") not in {"failed", "blocked"}:
            summary_rows.append({"task_id": row["task_id"], "status": "skipped_not_failed"})
            continue

        row["attempts"] = int(row.get("attempts", 0) or 0) + 1
        row["started_at"] = now_iso()
        row["status"] = "running"
        row["last_error"] = ""
        write_json(STATE_PATH, state)

        drama = row["drama_folder_name"]
        video_id = row["video_ids"][0]
        safe_drama = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in drama).strip()
        base_out = ROOT / "qa_reports" / "queue" / safe_drama / f"{video_id}_{row['attempts']}"

        plan_result = run_deliver(drama, accounts, video_id, "plan-only", base_out.with_suffix(".plan_only.json"))
        row["last_plan_report"] = plan_result["json_out"]
        if not report_ok(plan_result):
            row["status"] = "blocked"
            row["last_error"] = (plan_result.get("stderr") or plan_result.get("stdout") or "plan_only_failed")[:2000]
            row["finished_at"] = now_iso()
            record_incident(
                error_code="PLAN_PREFLIGHT_FAILED",
                stage="plan_only",
                drama=drama,
                video_id=video_id,
                symptom=row["last_error"],
                repair_attempts=row["attempts"],
            )
            write_json(STATE_PATH, state)
            summary_rows.append({"task_id": row["task_id"], "status": row["status"], "phase": "plan-only", "report": row["last_plan_report"]})
            continue

        if args.plan_only:
            row["status"] = "plan_only_passed"
            row["finished_at"] = now_iso()
            write_json(STATE_PATH, state)
            summary_rows.append({"task_id": row["task_id"], "status": "plan_only_passed", "phase": "plan-only", "report": row["last_plan_report"]})
            continue

        stability = run_formal_stability_gate(drama, accounts, video_id)
        if stability["status"] != "passed":
            row["status"] = "blocked"
            row["last_error"] = (stability.get("stderr") or stability.get("stdout") or "formal_stability_gate_failed")[:2000]
            row["finished_at"] = now_iso()
            record_incident(
                error_code="RULE_DRIFT_DETECTED",
                stage="formal_stability_gate",
                drama=drama,
                video_id=video_id,
                symptom=row["last_error"],
            )
            write_json(STATE_PATH, state)
            summary_rows.append({"task_id": row["task_id"], "status": row["status"], "phase": "formal-stability"})
            continue

        final_copy = run_final_copy_reconciliation(drama, accounts, video_id)
        if final_copy["status"] != "passed":
            row["status"] = "blocked"
            row["last_error"] = "local_final_copy_reconciliation_failed"
            row["finished_at"] = now_iso()
            write_json(STATE_PATH, state)
            summary_rows.append({"task_id": row["task_id"], "status": row["status"], "phase": "final-copy", "details": final_copy["rows"]})
            continue

        execute_result = run_deliver(drama, accounts, video_id, "execute", base_out.with_suffix(".execute.json"))
        row["last_execute_report"] = execute_result["json_out"]
        if report_ok(execute_result):
            row["status"] = "passed"
            row["last_error"] = ""
        else:
            row["status"] = "failed"
            row["last_error"] = (execute_result.get("stderr") or execute_result.get("stdout") or "execute_failed")[:2000]
            record_incident(
                error_code="DELIVERY_EXECUTION_FAILED",
                stage="execute",
                drama=drama,
                video_id=video_id,
                symptom=row["last_error"],
                repair_attempts=row["attempts"],
            )
        row["finished_at"] = now_iso()
        write_json(STATE_PATH, state)
        summary_rows.append({"task_id": row["task_id"], "status": row["status"], "phase": "execute", "report": row["last_execute_report"]})

    final = {
        "status": "passed" if all(item.get("status") in {"passed", "plan_only_passed", "skipped_passed", "skipped_not_failed"} for item in summary_rows) else "partial",
        "dramas": dramas,
        "accounts": accounts,
        "video_ids": video_ids,
        "state_path": str(STATE_PATH).replace("\\", "/"),
        "task_count": len(planned_tasks),
        "rows": summary_rows,
    }
    write_json(Path(args.json_out), final)
    print(json.dumps(final, ensure_ascii=False))
    return 0 if final["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
