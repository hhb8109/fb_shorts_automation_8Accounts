#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SKILL_PYTHON = Path(r"C:/Users/39066/.openclaw/skills/jianying-editor-skill/.venv/Scripts/python.exe")
FFMPEG = Path(r"D:/剪映5.9Windows/JianyingPro/5.9.0.11632/ffmpeg.exe")
SOURCE_B_ROLL = Path(r"D:/fb_shorts_automation/dedupe_assets/video_b_pool")
EXPERIMENT_B_ROLL = ROOT / "dedupe_assets" / "video_b_pool"


def check_json(path: Path) -> dict[str, Any]:
    try:
        json.loads(path.read_text(encoding="utf-8-sig"))
        return {"path": str(path).replace("\\", "/"), "status": "passed"}
    except Exception as exc:
        return {"path": str(path).replace("\\", "/"), "status": "failed", "error": f"{type(exc).__name__}:{exc}"}


def load_project_rules() -> dict[str, Any]:
    return checkable_json(ROOT / "configs" / "eight_account_experiment_rules.json")


def checkable_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return {}


def media_duration(path: Path) -> float | None:
    code = (
        "from pymediainfo import MediaInfo\n"
        "import sys\n"
        "m=MediaInfo.parse(sys.argv[1])\n"
        "v=next((t for t in m.tracks if t.track_type=='Video'),None)\n"
        "print(float(v.duration)/1000 if v and v.duration else '')"
    )
    proc = subprocess.run(
        [str(SKILL_PYTHON), "-c", code, str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        return float(proc.stdout.strip())
    except Exception:
        return None


def check_b_roll(enabled: bool) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for index in range(1, 9):
        target = EXPERIMENT_B_ROLL / f"{index}.mp4"
        source = SOURCE_B_ROLL / f"{index}.mp4"
        duration = media_duration(target) if enabled and target.exists() else None
        rows.append({
            "index": index,
            "enabled": enabled,
            "experiment_path": str(target).replace("\\", "/"),
            "experiment_exists": target.exists(),
            "experiment_size": target.stat().st_size if target.exists() else 0,
            "experiment_duration_seconds": duration,
            "source_path": str(source).replace("\\", "/"),
            "source_exists": source.exists(),
            "source_size": source.stat().st_size if source.exists() else 0,
            "status": "passed" if (not enabled or (target.exists() and (duration or 0) > 0)) else "failed",
        })
    return rows


def check_scripts() -> dict[str, Any]:
    scripts = sorted((ROOT / "scripts").glob("*.py"))
    proc = subprocess.run(
        [str(SKILL_PYTHON), "-m", "py_compile", *map(str, scripts)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "status": "passed" if proc.returncode == 0 else "failed",
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def check_quality_guard() -> dict[str, Any]:
    proc = subprocess.run(
        [str(SKILL_PYTHON), str(ROOT / "scripts" / "quality_flow_guard.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return {
        "status": "passed" if proc.returncode == 0 else "failed",
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def check_render_hook(drama: str, account: str, video_id: str) -> dict[str, Any]:
    out = ROOT / "qa_reports" / "project_health_check_planonly.json"
    cmd = [
        str(SKILL_PYTHON),
        str(ROOT / "scripts" / "deliver_accounts.py"),
        "--drama", drama,
        "--accounts", account,
        "--video-ids", video_id,
        "--plan-only",
        "--storage-profile", "d_drive",
        "--json-out", str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    report = json.loads(out.read_text(encoding="utf-8-sig")) if out.exists() else {}
    render_job = ROOT / "render_jobs" / drama / account / "render_job.json"
    hook = None
    if render_job.exists():
        job = json.loads(render_job.read_text(encoding="utf-8-sig"))
        for video in job.get("videos", []):
            if video.get("video_id") == video_id:
                hook = video.get("00_screen_hook")
                break
    account_results = report.get("results", []) if isinstance(report.get("results"), list) else []
    nested_blocking = []
    for item in account_results:
        if isinstance(item, dict) and item.get("blocking_issues"):
            nested_blocking.extend(str(x) for x in item.get("blocking_issues", []))
    return {
        "status": "passed" if proc.returncode == 0 and report.get("status") == "passed" and isinstance(hook, dict) and not nested_blocking else "failed",
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "plan_report": report,
        "render_job": str(render_job).replace("\\", "/"),
        "hook_present": isinstance(hook, dict),
        "hook": hook,
        "nested_blocking_issues": nested_blocking,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Health check for the isolated 8-account production project.")
    parser.add_argument("--drama", default="1.Dance The Jerk Away")
    parser.add_argument("--account", default="account_02")
    parser.add_argument("--video-id", default="04_long_conversion_preview")
    parser.add_argument("--render-smoke", action="store_true", help="Explicitly run a scoped plan-only smoke. This writes render-job/evidence artifacts and requires a current-contract plan.")
    parser.add_argument("--skip-render-smoke", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--json-out", default=str(ROOT / "qa_reports" / "project_health_check.json"))
    args = parser.parse_args()

    project_rules = load_project_rules()
    json_files = [
        ROOT / "configs" / "eight_account_experiment_rules.json",
        ROOT / "configs" / "formal_production_contract.json",
        ROOT / "configs" / "visual_hook_verification_rules.json",
        ROOT / "configs" / "company_ui_rules.json",
        ROOT / "configs" / "account_dedupe_subtitle_filter_rules.json",
        ROOT / "configs" / "storage_profiles.json",
    ]
    result = {
        "project_root": str(ROOT).replace("\\", "/"),
        "boundary": {
            "forbidden_write_roots": ["D:/fb_shorts_automation", "D:/output", "D:/inbox"],
            "allowed_project_root": str(ROOT).replace("\\", "/"),
            "output_root": "D:/output_8Accounts",
            "inbox_root": "D:/inbox_8Accounts",
        },
        "tools": {
            "skill_python": str(SKILL_PYTHON).replace("\\", "/"),
            "skill_python_exists": SKILL_PYTHON.exists(),
            "ffmpeg": str(FFMPEG).replace("\\", "/"),
            "ffmpeg_exists": FFMPEG.exists(),
        },
        "json_configs": [check_json(path) for path in json_files],
        "scripts": check_scripts(),
        "quality_flow_guard": check_quality_guard(),
        "b_roll_pool": check_b_roll(bool(project_rules.get("b_roll_overlay_enabled", project_rules.get("dedupe_pool_enabled", False)))),
        "render_hook_smoke": (
            check_render_hook(args.drama, args.account, args.video_id)
            if args.render_smoke and not args.skip_render_smoke
            else {"status": "skipped", "reason": "explicit_render_smoke_not_requested"}
        ),
    }
    failed = []
    failed.extend([f"json:{item['path']}" for item in result["json_configs"] if item.get("status") != "passed"])
    failed.extend([f"b_roll:{item['index']}" for item in result["b_roll_pool"] if item.get("status") != "passed"])
    if result["scripts"].get("status") != "passed":
        failed.append("scripts:py_compile")
    if result["quality_flow_guard"].get("status") != "passed":
        failed.append("quality_flow_guard")
    if result["render_hook_smoke"].get("status") not in {"passed", "skipped"}:
        failed.append("render_hook_smoke")
    if not result["tools"]["skill_python_exists"]:
        failed.append("tool:skill_python_missing")
    if not result["tools"]["ffmpeg_exists"]:
        failed.append("tool:ffmpeg_missing")
    result["status"] = "passed" if not failed else "failed"
    result["blocking_issues"] = failed
    out_path = Path(args.json_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "blocking_issues": failed, "json_out": str(out_path).replace("\\", "/")}, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
