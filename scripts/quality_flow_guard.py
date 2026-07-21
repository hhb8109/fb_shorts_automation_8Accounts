#!/usr/bin/env python3
"""Lightweight quality-flow guard for the 8-account project.

This guard is intentionally non-production: it does not create render jobs,
Jianying drafts, exports, or Description output. It summarizes the current
contract/gate health so Codex can avoid rereading large rule files while still
catching rule, script, and validator drift before formal production.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "formal_production_contract.json"
EIGHT_RULES = ROOT / "configs" / "eight_account_experiment_rules.json"
SCRIPT_ALLOWLIST = ROOT / "configs" / "formal_script_allowlist.json"
SKILL_PYTHON = Path(r"C:/Users/39066/.openclaw/skills/jianying-editor-skill/.venv/Scripts/python.exe")
PY = SKILL_PYTHON if SKILL_PYTHON.exists() else Path(sys.executable)


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        return {"__read_error__": f"{type(exc).__name__}:{exc}"}


def run_cmd(args: list[str]) -> dict[str, Any]:
    proc = subprocess.run(args, cwd=str(ROOT), text=True, capture_output=True, encoding="utf-8", errors="replace")
    stdout = proc.stdout.strip()
    parsed = None
    if stdout:
        try:
            parsed = json.loads(stdout)
        except Exception:
            try:
                parsed = json.loads(stdout.splitlines()[-1])
            except Exception:
                parsed = None
    return {
        "cmd": [str(item).replace("\\", "/") for item in args],
        "returncode": proc.returncode,
        "stdout_tail": stdout[-3000:],
        "stderr_tail": proc.stderr.strip()[-3000:],
        "json": parsed,
        "status": "passed" if proc.returncode == 0 else "failed",
    }


def py_compile_all() -> dict[str, Any]:
    files = sorted(str(path) for path in (ROOT / "scripts").glob("*.py"))
    return run_cmd([str(PY), "-m", "py_compile", *files])


def contract_consistency() -> dict[str, Any]:
    issues: list[str] = []
    contract = read_json(CONTRACT)
    eight = read_json(EIGHT_RULES)
    for name, payload in (("contract", contract), ("eight_rules", eight)):
        if isinstance(payload, dict) and payload.get("__read_error__"):
            issues.append(f"{name}:json_read_failed:{payload['__read_error__']}")
    hashtags = contract.get("publish_copy", {}).get("hashtags", {}) if isinstance(contract, dict) else {}
    expected_order = ["category_hashtag", "drama_title_hashtag", "#MoboReels"]
    if hashtags.get("exact_order_required") != expected_order:
        issues.append("contract:hashtag_exact_order_required_mismatch")
    if int(hashtags.get("min_count", 0) or 0) != 3 or int(hashtags.get("max_count", 0) or 0) != 3:
        issues.append("contract:hashtag_count_not_exactly_3")
    if hashtags.get("brand_hashtag_must_be_last") != "#MoboReels":
        issues.append("contract:brand_hashtag_not_moboreels")
    if eight.get("scope", {}).get("max_accounts") != 8:
        issues.append("eight_rules:max_accounts_not_8")
    allowed_accounts = eight.get("scope", {}).get("allowed_accounts", [])
    expected_accounts = [f"account_{index:02d}" for index in range(1, 9)]
    if allowed_accounts != expected_accounts:
        issues.append("eight_rules:allowed_accounts_mismatch")
    angles = eight.get("account_angles", {})
    missing_angles = [account for account in expected_accounts if not angles.get(account)]
    if missing_angles:
        issues.append("eight_rules:missing_account_angles:" + ",".join(missing_angles))
    if eight.get("dedupe_pool_enabled") is not True or eight.get("b_roll_overlay_enabled") is not True:
        issues.append("eight_rules:b_roll_overlay_not_enabled")
    if not eight.get("account_effect_bundle_enabled"):
        issues.append("eight_rules:account_effect_bundle_disabled")
    borders = eight.get("account_border_effect_mapping", {})
    if sorted(borders) != expected_accounts:
        issues.append("eight_rules:account_border_effect_mapping_incomplete")
    visual_dedupe = contract.get("jianying_visual_dedupe", {})
    if not visual_dedupe.get("active"):
        issues.append("contract:jianying_visual_dedupe_disabled")
    if not visual_dedupe.get("b_roll_overlay", {}).get("enabled"):
        issues.append("contract:b_roll_overlay_disabled")
    if float(visual_dedupe.get("b_roll_overlay", {}).get("uniform_opacity", -1)) != 0.015:
        issues.append("contract:b_roll_overlay_opacity_not_0_015")
    hook_layout = contract.get("jianying_hook_layout", {})
    if abs(float(hook_layout.get("line_1_yellow_transform_y", 99)) - (-0.6710416667)) > 0.002:
        issues.append("contract:yellow_hook_y_mismatch")
    if abs(float(hook_layout.get("line_2_white_transform_y", 99)) - (-0.78125)) > 0.002:
        issues.append("contract:white_hook_y_mismatch")
    arrow_groups = hook_layout.get("arrow_groups", {})
    if int(arrow_groups.get("required_count", 0) or 0) != 1:
        issues.append("contract:pre_ending_arrow_group_count_mismatch")
    if arrow_groups.get("required_group_ids") != ["pre_ending"]:
        issues.append("contract:pre_ending_arrow_group_ids_mismatch")
    if arrow_groups.get("start_rule") != "screen_hook_end_seconds" or float(arrow_groups.get("start_seconds", -1)) != 3.0:
        issues.append("contract:continuous_arrow_start_rule_mismatch")
    if arrow_groups.get("end_rule") != "final_story_end_seconds_before_black_cta":
        issues.append("contract:continuous_arrow_end_rule_mismatch")
    drama_title = contract.get("jianying_drama_title", {})
    if not drama_title.get("active") or drama_title.get("track_name") != "DramaTitle":
        issues.append("contract:drama_title_not_active")
    drama_style = drama_title.get("calibrated_style", {})
    if (
        float(drama_style.get("transform_x", 99)) != 0.0
        or float(drama_style.get("transform_y", 99)) != 0.9
        or float(drama_style.get("font_size", 0)) != 6.0
        or str(drama_style.get("text_color", "")).upper() != "#FE5252"
    ):
        issues.append("contract:drama_title_calibrated_style_mismatch")
    drama_overflow = drama_title.get("overflow_policy", {})
    if not drama_overflow.get("auto_wrap_required") or int(drama_overflow.get("maximum_lines", 0) or 0) != 3:
        issues.append("contract:drama_title_overflow_policy_mismatch")
    continuity = contract.get("editorial_continuity", {})
    expected_optional_segment_counts = {
        "04_long_conversion_preview": [1, 4],
        "05_narrated_highlight": [1, 3],
    }
    if continuity.get("default_short_segment_count_range") != [3, 8]:
        issues.append("contract:dynamic_short_segment_count_default_mismatch")
    actual_segment_counts = continuity.get("segment_count_by_video_id", {})
    if any(actual_segment_counts.get(key) != value for key, value in expected_optional_segment_counts.items()):
        issues.append("contract:continuous_scene_segment_counts_mismatch")
    if int(continuity.get("short_video_compiled_story_clip_count_max", 0) or 0) != 8:
        issues.append("contract:short_video_compiled_story_clip_count_not_8")
    if continuity.get("default_short_output_duration_range_seconds") != [50, 60]:
        issues.append("contract:dynamic_short_duration_not_50_to_60")
    gradient = contract.get("reel_monetization_gradient", {})
    if not gradient.get("active") or int(gradient.get("cycle_size", 0) or 0) != 4:
        issues.append("contract:four_reel_gradient_missing")
    if float(gradient.get("same_account_body_source_overlap_seconds_max", -1)) != 8.0:
        issues.append("contract:same_account_body_overlap_not_8s")
    if (
        continuity.get("hook_target_duration_is_hard_for_flashforward_preview") is not True
        or continuity.get("hook_target_duration_seconds") != [3, 5]
        or continuity.get("hook_may_not_extend_past_5_seconds") is not True
    ):
        issues.append("contract:flashforward_hard_3_to_5_second_rule_missing")
    ending_cta = contract.get("ending_black_cta", {})
    if (
        ending_cta.get("active") is not True
        or ending_cta.get("rotating_keyword_list_forbidden") is not True
        or ending_cta.get("fixed_suffix_forbidden") is not True
        or ending_cta.get("must_bind_final_cliffhanger_segment") is not True
        or ending_cta.get("line_1_must_equal_cliffhanger_question_after_normalization") is not True
        or ending_cta.get("template_reuse_must_be_detected_by_normalized_text_comparison_not_model_boolean") is not True
    ):
        issues.append("contract:evidence_grounded_ending_cta_rule_missing")
    if (
        continuity.get("opening_visual_verification_required_for_every_short") is not True
        or int(continuity.get("opening_visual_verification_minimum_frames", 0) or 0) != 3
        or float(continuity.get("opening_visual_verification_minimum_confidence", 0) or 0) != 0.85
        or continuity.get("planner_boolean_or_score_self_attestation_is_not_visual_evidence") is not True
    ):
        issues.append("contract:verified_strong_opening_rule_missing")
    eight_continuity = eight.get("editorial_continuity_policy", {})
    if eight_continuity.get("default_short_segment_count_range") != [3, 8]:
        issues.append("eight_rules:dynamic_short_segment_count_default_mismatch")
    eight_segment_counts = eight_continuity.get("segment_count_by_video_id", {})
    if any(eight_segment_counts.get(key) != value for key, value in expected_optional_segment_counts.items()):
        issues.append("eight_rules:continuous_scene_segment_counts_mismatch")
    if int(eight_continuity.get("short_video_compiled_story_clip_count_max", 0) or 0) != 8:
        issues.append("eight_rules:short_video_compiled_story_clip_count_not_8")
    if eight_continuity.get("default_short_output_duration_range_seconds") != [50, 60]:
        issues.append("eight_rules:dynamic_short_duration_not_50_to_60")
    arrow_policy = eight.get("screen_hook_layout_policy", {}).get("arrow_group_policy", {})
    if arrow_policy.get("required_groups") != ["pre_ending"] or arrow_policy.get("post_hook_forbidden") is not True:
        issues.append("eight_rules:legacy_post_hook_arrow_not_retired")
    if arrow_policy.get("start_rule") != "screen_hook_end_seconds" or arrow_policy.get("end_rule") != "final_story_end_seconds_before_black_cta":
        issues.append("eight_rules:continuous_arrow_timing_mismatch")
    drama_title_policy = eight.get("screen_hook_layout_policy", {}).get("drama_title_policy", {})
    if not drama_title_policy.get("required") or drama_title_policy.get("track_name") != "DramaTitle":
        issues.append("eight_rules:drama_title_policy_missing")
    pre_export_contract = contract.get("production_gate", {}).get("pre_export_render_job_gate", {})
    if not pre_export_contract.get("required_before_jianying_draft_or_export"):
        issues.append("contract:pre_export_render_job_gate_disabled")
    if not pre_export_contract.get("validated_pair_count_must_equal_requested_scope"):
        issues.append("contract:pre_export_pair_count_gate_disabled")
    if not eight.get("pre_export_account_batch_policy", {}).get("must_run_before_any_jianying_draft_or_export"):
        issues.append("eight_rules:pre_export_account_batch_gate_disabled")
    return {
        "status": "passed" if not issues else "failed",
        "issues": issues,
        "hashtag_exact_order_required": hashtags.get("exact_order_required"),
        "allowed_accounts": allowed_accounts,
        "b_roll_overlay_enabled": bool(eight.get("b_roll_overlay_enabled")),
        "account_effect_bundle_enabled": bool(eight.get("account_effect_bundle_enabled")),
        "account_border_effect_count": len(borders),
    }


def formal_script_boundary() -> dict[str, Any]:
    allowlist = read_json(SCRIPT_ALLOWLIST)
    issues: list[str] = []
    formal_paths = list(allowlist.get("formal_entrypoints", [])) + list(allowlist.get("formal_modules", []))
    for rel in formal_paths:
        if not (ROOT / rel).is_file():
            issues.append(f"formal_path_missing:{rel}")
    archived_paths = list(allowlist.get("legacy_entrypoints", [])) + list(allowlist.get("forbidden_formal_paths", []))
    archived_basenames = {Path(rel).name for rel in archived_paths}
    leaked = sorted(path.name for path in (ROOT / "scripts").glob("*") if path.name in archived_basenames)
    if leaked:
        issues.append("archived_script_leaked_into_formal_scripts:" + ",".join(leaked))
    return {
        "status": "passed" if not issues else "failed",
        "issues": issues,
        "formal_entrypoints": allowlist.get("formal_entrypoints", []),
        "formal_module_count": len(allowlist.get("formal_modules", [])),
        "archived_script_leaks": leaked,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Non-production quality-flow guard for drift-safe, token-light handoffs.")
    parser.add_argument("--json-out", default=str(ROOT / "qa_reports" / "quality_flow_guard.json"))
    args = parser.parse_args()

    checks = {
        "rule_drift_audit": run_cmd([str(PY), "scripts/audit_rule_drift.py"]),
        "formal_stability_gate": run_cmd([str(PY), "scripts/formal_stability_gate.py", "--allow-unscoped-nonproduction"]),
        "py_compile_all_scripts": py_compile_all(),
        "contract_consistency": contract_consistency(),
        "formal_script_boundary": formal_script_boundary(),
        "account_effect_broll_regression": run_cmd(
            [str(PY), "scripts/test_account_effect_broll_regression.py"]
        ),
        "continuity_first_originality_regression": run_cmd(
            [str(PY), "scripts/test_continuity_first_originality_regression.py"]
        ),
        "local_final_copy_reconcile_compile": run_cmd(
            [str(PY), "-m", "py_compile", "scripts/local_final_copy_reconcile.py"]
        ),
        "hook_layout_arrow_regression": run_cmd(
            [str(PY), "scripts/test_hook_layout_dual_arrow_regression.py"]
        ),
        "drama_title_regression": run_cmd(
            [str(PY), "scripts/test_drama_title_regression.py"]
        ),
    }
    failed = [name for name, check in checks.items() if check.get("status") != "passed"]
    result = {
        "status": "passed" if not failed else "failed",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "non_production_guard": True,
        "writes_formal_outputs": False,
        "failed_checks": failed,
        "checks": checks,
        "token_saving_policy": {
            "read_current_contract_not_legacy_artifacts": True,
            "prefer_queue_unit": "one_drama_one_video_id_requested_accounts",
            "local_model_selection_strategy": "local_model_candidates_under_ai_assists/local_model",
            "repair_scope": "failed_field_or_single_account_video_only",
            "never_skip_quality_gates_for_token_savings": True,
        },
    }
    out = Path(args.json_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "failed_checks": failed, "json_out": str(out).replace("\\", "/")}, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
