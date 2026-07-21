#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate(path: Path) -> dict:
    data = load_json(path)
    issues = []
    content_report = data.get("content_originality_report", {})
    quality_priority_warning_only = (
        isinstance(content_report, dict)
        and content_report.get("status") == "passed"
        and not content_report.get("blocking_issues")
        and any(str(item).startswith("medium_long_quality_priority_overlap:") for item in content_report.get("warnings", []))
    )
    if data.get("delivery_status") == "passed" and data.get("originality_status") == "passed":
        if data.get("originality_score", 0) < 70 and not quality_priority_warning_only:
            issues.append("score_below_70")
        if data.get("source_transform_score", 0) < 75 and not quality_priority_warning_only:
            issues.append("source_transform_score_below_75")
        if data.get("plot_restructure_level", 0) < 3 and not quality_priority_warning_only:
            issues.append("plot_restructure_level_below_3")
        if data.get("limited_originality_risk") not in {"low", "medium"} and not quality_priority_warning_only:
            issues.append("limited_originality_risk_too_high")
        if data.get("watchbait_risk") != "low":
            issues.append("watchbait_risk_not_low")
        if data.get("simple_caption_border_speed_change_only"):
            issues.append("simple_caption_border_speed_change_only")
        if not data.get("company_ui_signature_present"):
            issues.append("company_ui_signature_missing")
        if not data.get("account_series_profile_present"):
            issues.append("account_series_profile_missing")
        if not data.get("first_3s_conflict_stamp_present"):
            issues.append("first_3s_conflict_stamp_missing")
        if data.get("first_3s_hook_score", 0) < 80:
            issues.append("first_3s_hook_score_below_80")
        if data.get("first_3s_visual_shock_score", 0) < 18:
            issues.append("first_3s_visual_shock_score_below_18")
        if data.get("first_3s_emotional_resonance_score", 0) < 15:
            issues.append("first_3s_emotional_resonance_score_below_15")
        if not data.get("next_second_urgency"):
            issues.append("next_second_urgency_missing")
        if not data.get("retention_beats_present"):
            issues.append("retention_beats_missing")
        if data.get("external_same_source_differentiation_risk") == "high":
            issues.append("external_same_source_differentiation_risk_high")
        if not data.get("free_value_delivered"):
            issues.append("free_value_delivered_missing")
        if not data.get("paid_continuation_reason"):
            issues.append("paid_continuation_reason_missing")
        if not data.get("conversion_angle"):
            issues.append("conversion_angle_missing")
        if not data.get("visual_variant_applied"):
            issues.append("visual_variant_not_applied")
        if not data.get("ending_cta_hook_different"):
            issues.append("ending_cta_hook_not_different")
        if data.get("ending_cta_duplicate_template_detected"):
            issues.append("ending_cta_duplicate_template_detected")
        if data.get("ending_cta_near_duplicate_template_detected"):
            issues.append("ending_cta_near_duplicate_template_detected")
        if data.get("ending_cta_generic_line_detected"):
            issues.append("ending_cta_generic_line_detected")
        if data.get("ending_cta_declared_template_reuse"):
            issues.append("ending_cta_declared_template_reuse")
        if data.get("ending_cta_missing_or_invalid"):
            issues.append("ending_cta_missing_or_invalid")
        if data.get("ending_cta_fixed_suffix_absent") is not True:
            issues.append("ending_cta_fixed_suffix_detected")
        if not data.get("publish_copy_different"):
            issues.append("publish_copy_not_different")
        if data.get("opening_10s_duplicate"):
            issues.append("opening_10s_duplicate")
    status = "passed" if not issues and data.get("originality_status") == "passed" else "failed"
    return {
        "status": status,
        "checked_path": str(path).replace("\\", "/"),
        "ending_cta_hook_different": data.get("ending_cta_hook_different"),
        "ending_cta_duplicate_template_detected": data.get("ending_cta_duplicate_template_detected"),
        "ending_cta_near_duplicate_template_detected": data.get("ending_cta_near_duplicate_template_detected"),
        "ending_cta_generic_line_detected": data.get("ending_cta_generic_line_detected"),
        "ending_cta_fixed_suffix_absent": data.get("ending_cta_fixed_suffix_absent"),
        "source_transform_score": data.get("source_transform_score"),
        "limited_originality_risk": data.get("limited_originality_risk"),
        "watchbait_risk": data.get("watchbait_risk"),
        "company_ui_signature_present": data.get("company_ui_signature_present"),
        "account_series_profile_present": data.get("account_series_profile_present"),
        "first_3s_conflict_stamp_present": data.get("first_3s_conflict_stamp_present"),
        "first_3s_hook_score": data.get("first_3s_hook_score"),
        "first_3s_visual_shock_score": data.get("first_3s_visual_shock_score"),
        "first_3s_emotional_resonance_score": data.get("first_3s_emotional_resonance_score"),
        "next_second_urgency": data.get("next_second_urgency"),
        "retention_beats_present": data.get("retention_beats_present"),
        "external_same_source_differentiation_risk": data.get("external_same_source_differentiation_risk"),
        "conversion_angle": data.get("conversion_angle"),
        "issues": issues or data.get("blocking_issues", []),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args()
    result = validate(Path(args.path))
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())




