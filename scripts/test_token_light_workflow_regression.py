#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run_json(*args: str) -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    output = subprocess.check_output([sys.executable, *args], cwd=ROOT, text=True, encoding="utf-8", env=env)
    return json.loads(output)


def sample_drama() -> str:
    base = ROOT / "ai_assists" / "local_model"
    candidates = sorted(path.name for path in base.iterdir() if (path / "story_publish_candidates.json").exists())
    if not candidates:
        raise AssertionError("No local-model candidate fixture is available.")
    return candidates[0]


def test_contract_declares_token_light_workflow() -> None:
    contract = read_json(ROOT / "configs" / "formal_production_contract.json")
    workflow = contract.get("token_light_state_workflow")
    assert workflow and workflow.get("active") is True
    assert workflow.get("production_video_format_unchanged") is True
    assert workflow["hook_quality_protection"]["hook_discovery_must_keep_global_source_view"] is True
    assert workflow["hook_quality_protection"]["hook_selection_from_local_slices_only_forbidden"] is True
    assert workflow["slice_tools"]["candidate_slice"] == "scripts/formal_read_slice.py --kind candidate"


def test_allowlist_contains_read_only_state_tools() -> None:
    allowlist = read_json(ROOT / "configs" / "formal_script_allowlist.json")
    modules = set(allowlist.get("formal_modules") or [])
    for script in {
        "scripts/formal_read_state.py",
        "scripts/formal_read_slice.py",
        "scripts/formal_read_qa_failures.py",
        "scripts/formal_hook_index.py",
    }:
        assert script in modules


def test_state_and_hook_tools_return_compact_json() -> None:
    drama = sample_drama()
    state = run_json("scripts/formal_read_state.py", "--drama", drama, "--accounts", "account_01", "--videos", "short_001")
    assert state["status"] == "ok"
    assert state["contract"]["production_format_unchanged"] is True
    assert state["local_model"]["candidate_exists"] is True
    assert state["next_reads"]["hook_index"] == "scripts/formal_hook_index.py --print"

    hooks = run_json("scripts/formal_hook_index.py", "--drama", drama, "--print")
    assert hooks["record_count"] > 0
    first = hooks["records"][0]
    assert "hook_candidate_id" in first
    assert "video_id" in first
    assert "account_id" in first


def test_candidate_slice_limits_scope() -> None:
    drama = sample_drama()
    result = run_json(
        "scripts/formal_read_slice.py",
        "--drama",
        drama,
        "--kind",
        "candidate",
        "--account",
        "account_01",
        "--video",
        "short_001",
    )
    assert result["kind"] == "candidate"
    assert result["match_count"] <= 1
    if result["match_count"]:
        match = result["matches"][0]
        assert match["account_id"] == "account_01"
        assert match["video_id"] == "short_001"
        assert "segments" not in match


def main() -> None:
    tests = [
        test_contract_declares_token_light_workflow,
        test_allowlist_contains_read_only_state_tools,
        test_state_and_hook_tools_return_compact_json,
        test_candidate_slice_limits_scope,
    ]
    failures: list[str] = []
    for test in tests:
        try:
            test()
        except Exception as exc:  # noqa: BLE001 - standalone regression script reports compact failures.
            failures.append(f"{test.__name__}: {exc}")
    if failures:
        print(json.dumps({"status": "failed", "failures": failures}, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    print(json.dumps({"status": "passed", "test_count": len(tests)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
