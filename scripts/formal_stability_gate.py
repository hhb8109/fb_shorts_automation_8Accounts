#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def run_cmd(args: list[str]) -> dict:
    proc = subprocess.run(args, cwd=str(ROOT), text=True, capture_output=True, encoding="utf-8", errors="replace")
    parsed = None
    stdout = proc.stdout.strip()
    if stdout:
        try:
            parsed = json.loads(stdout)
        except Exception:
            try:
                parsed = json.loads(stdout.splitlines()[-1])
            except Exception:
                parsed = None
    return {"cmd": args, "returncode": proc.returncode, "stdout_tail": stdout[-2000:], "stderr_tail": proc.stderr.strip()[-2000:], "json": parsed}


def regression_checks() -> list[dict]:
    checks: list[dict] = []
    for path in sorted((ROOT / "scripts").glob("test_*_regression.py")):
        retired_external_model_tests = {
            "test_external_provider_story_assist_regression.py",
            "test_external_provider_pipeline_regression.py",
            "test_external_provider_router_regression.py",
            "test_formal_contract_regression.py",
            "test_formal_plan_schema_regression.py",
        }
        if path.name in retired_external_model_tests:
            continue
        checks.append(
            {
                "name": path.stem,
                **run_cmd([PY, str(path.relative_to(ROOT)).replace("\\", "/")]),
            }
        )
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description="Aggregate current-contract stability checks before formal delivery.")
    parser.add_argument("--plan", help="Optional codex_final_reel_plan JSON path for account-angle validation.")
    parser.add_argument("--accounts", default="")
    parser.add_argument("--video-ids", default="")
    parser.add_argument("--strict-account-angle", action="store_true")
    parser.add_argument("--allow-unscoped-nonproduction", action="store_true")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    checks = []
    checks.append({"name": "rule_drift_audit", **run_cmd([PY, "scripts/audit_rule_drift.py"])})
    checks.extend(regression_checks())
    if args.plan:
        if not args.accounts or not args.video_ids:
            checks.append({
                "name": "formal_scope",
                "returncode": 2,
                "stdout_tail": "",
                "stderr_tail": "Formal plan validation requires --accounts and --video-ids.",
                "json": None,
            })
        preflight_cmd = [PY, "scripts/plan_preflight_qc.py", "--plan", args.plan]
        if args.accounts:
            preflight_cmd += ["--accounts", args.accounts]
        if args.video_ids:
            preflight_cmd += ["--video-ids", args.video_ids]
        checks.append({"name": "plan_preflight", **run_cmd(preflight_cmd)})
        checks.append({
            "name": "plan_certification",
            **run_cmd([
                PY,
                "scripts/validate_plan_certification.py",
                "--plan",
                args.plan,
                "--accounts",
                args.accounts,
                "--video-ids",
                args.video_ids,
            ]),
        })
        cmd = [PY, "scripts/validate_account_angle_segments.py", "--plan", args.plan]
        if args.accounts:
            cmd += ["--accounts", args.accounts]
        if args.video_ids:
            cmd += ["--video-ids", args.video_ids]
        if args.strict_account_angle:
            cmd += ["--strict"]
        checks.append({"name": "account_angle_segments", **run_cmd(cmd)})
        continuity_cmd = [
            PY,
            "scripts/validate_edit_continuity.py",
            "--plan", args.plan,
            "--accounts", args.accounts,
            "--video-ids", args.video_ids,
        ]
        checks.append({"name": "editorial_continuity", **run_cmd(continuity_cmd)})
    elif not args.allow_unscoped_nonproduction:
        checks.append({
            "name": "formal_scope",
            "returncode": 2,
            "stdout_tail": "",
            "stderr_tail": "Unscoped formal stability passes are forbidden. Provide --plan, --accounts, and --video-ids.",
            "json": None,
        })

    failed = [c for c in checks if c["returncode"] != 0]
    result = {
        "status": "passed" if not failed else "failed",
        "check_count": len(checks),
        "failed_count": len(failed),
        "checks": checks,
    }
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
