#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "formal_production_contract.json"

DEFAULT_ACTIVE_FILES = [
    "AGENTS.md",
    "START_HERE.md",
    "FORMAL_PRODUCTION_CONTRACT.md",
    "CODEX_STORY_PLANNING_PROMPT.md",
    "FIXED_DELIVERY_FLOW.md",
    "configs/eight_account_experiment_rules.json",
    "configs/facebook_reels_policy.json",
    "configs/visual_hook_verification_rules.json",
    "scripts/local_final_copy_reconcile.py",
    "scripts/patch_review_draft_hook_layout.py",
    "scripts/visual_hook_verifier.py",
    "scripts/deliver_accounts.py",
    "scripts/production_queue.py",
    "scripts/project_health_check.py",
    "scripts/quality_flow_guard.py",
]

# These are active-production drift patterns. They intentionally ignore legacy
# plans/render jobs by default so old delivered artifacts do not poison new production.
RULES = [
    {
        "id": "candidate_stage_publish_copy_must_remain_disabled",
        "pattern": r"(?i)(publish[- ]copy candidates|candidate copy is not final|candidate copy in the planning input)",
        "files": [
            "AGENTS.md",
            "START_HERE.md",
            "FORMAL_PRODUCTION_CONTRACT.md",
            "CODEX_STORY_PLANNING_PROMPT.md",
            "FIXED_DELIVERY_FLOW.md",
        ],
        "severity": "blocking",
        "message": "Candidate-stage publish copy is disabled; only locked final_edit_evidence may drive local-model publish copy.",
    },
    {
        "id": "old_part123_90_to_120_duration",
        "pattern": r"(?i)(01_part1_hook|02_part2_relationship_emotion|03_part3_truth_clue|first three videos|part 1-3).{0,120}90\s*[-鈥?]\s*120",
        "files": ["AGENTS.md", "START_HERE.md", "FORMAL_PRODUCTION_CONTRACT.md", "CODEX_STORY_PLANNING_PROMPT.md", "FIXED_DELIVERY_FLOW.md", "configs/eight_account_experiment_rules.json", "configs/multi_account_delivery_rules.json", "scripts/deliver_accounts.py"],
        "severity": "blocking",
        "message": "Legacy 90-120 second short rules are retired; dynamic shorts require 50-60 seconds including the CTA.",
    },
    {
        "id": "retired_30_to_40_short_duration",
        "pattern": r"(?i)(dynamic short|short_NNN|01_part1_hook|02_part2_relationship_emotion|03_part3_truth_clue).{0,160}30\s*[-–—to_]+\s*40",
        "files": [
            "AGENTS.md",
            "START_HERE.md",
            "FORMAL_PRODUCTION_CONTRACT.md",
            "CODEX_STORY_PLANNING_PROMPT.md",
            "FIXED_DELIVERY_FLOW.md",
            "configs/eight_account_experiment_rules.json",
            "scripts/deliver_accounts.py",
        ],
        "severity": "blocking",
        "message": "Dynamic shorts require 50-60 seconds final exported duration including the 2-3 second black CTA.",
    },
    {
        "id": "old_exclusive_hook_shortage_blocker",
        "pattern": r"(?is)(BLOCKED_INSUFFICIENT_EXCLUSIVE_HOOK_EVIDENCE|exclusive hook evidence is insufficient.{0,120}block|must have exclusive 3-10s hooks.{0,120}block)",
        "files": [
            "configs/eight_account_experiment_rules.json",
            "scripts/deliver_accounts.py",
        ],
        "severity": "blocking",
        "message": "Insufficient exclusive-hook evidence alone must not reduce or block the requested account scope.",
    },
    {
        "id": "mandatory_scrambling_or_sliding",
        "pattern": r"(?is)(\bmust(?!_not).{0,80}scrambl|\brequire(?:d|s)?\b.{0,80}scrambl|semantic_safe_sliding_window_ms.{0,80}(when shared|required))",
        "files": [
            "configs/eight_account_experiment_rules.json",
            "scripts/deliver_accounts.py",
        ],
        "severity": "blocking",
        "message": "Body scrambling and timecode sliding are optional; they must never be mechanically required for dedupe.",
    },
    {
        "id": "legacy_fast_chop_or_microshot_hook",
        "pattern": r"(?is)(Fast-Chop Trailer Hook|5\s*-\s*6\s+micro[- ]shots|fast-chop non-linear trailer|account_08_micro_shots_allowed)",
        "files": [
            "AGENTS.md",
            "START_HERE.md",
            "FORMAL_PRODUCTION_CONTRACT.md",
            "CODEX_STORY_PLANNING_PROMPT.md",
            "configs/eight_account_experiment_rules.json",
        ],
        "severity": "blocking",
        "message": "Unstructured fast-chop and micro-shot trailers are retired; use the evidence-grounded flashforward/cause/return/cliffhanger structure.",
    },
    {
        "id": "legacy_required_post_hook_arrow",
        "pattern": r"(?is)(\"required_groups\"\s*:\s*\[[^\]]*\"post_hook\"|arrow_group[\"']?\s*:\s*[\"']post_hook[\"'])",
        "files": [
            "configs/eight_account_experiment_rules.json",
            "scripts/deliver_accounts.py",
            "scripts/patch_review_draft_hook_layout.py",
        ],
        "severity": "blocking",
        "message": "The 3-6 second post_hook arrow is retired; exactly one pre_ending arrow group is allowed.",
    },
    {
        "id": "old_screen_hook_coordinates",
        "pattern": r"(?is)(line_1_transform_y[\"']?\s*[:=]\s*0\.58|line_2_transform_y[\"']?\s*[:=]\s*0\.47)",
        "files": [
            "configs/eight_account_experiment_rules.json",
            "scripts/deliver_accounts.py",
        ],
        "severity": "blocking",
        "message": "Formal Hook Y coordinates must use the user-calibrated -0.6710416667/-0.78125 values.",
    },
    {
        "id": "nonuniform_or_old_broll_opacity",
        "pattern": r"(?is)(overlay_opacity[\"']?\s*[:=]\s*0\.(?:018|022|032|035|038|040|050|055))",
        "files": [
            "configs/eight_account_experiment_rules.json",
            "scripts/formal_jianying_dedupe.py",
            "scripts/deliver_accounts.py",
        ],
        "severity": "blocking",
        "message": "All eight formal B-roll overlays must use alpha 0.015.",
    },
    {
        "id": "fixed_cta_recommended_in_generator",
        "pattern": r"(?i)(such as\s+['\"]?link in the pinned comment below|binge the full series now!\s*link in the pinned comment below|return\s+f?.*link in the pinned comment below)",
        "files": ["scripts/local_final_copy_reconcile.py", "scripts/deliver_accounts.py"],
        "severity": "blocking",
        "message": "Generator/fallback must not recommend the fixed CTA template; use account/cut-specific pinned-comment redirects.",
    },
    {
        "id": "old_40_word_publish_copy_limit",
        "pattern": r"(?i)no more than 40 (?:english )?words|<=\s*40\s+words",
        "files": ["AGENTS.md", "START_HERE.md", "CODEX_STORY_PLANNING_PROMPT.md", "FIXED_DELIVERY_FLOW.md", "scripts/local_final_copy_reconcile.py", "scripts/deliver_accounts.py"],
        "severity": "blocking",
        "message": "Current contract removed Description word caps; use exactly 3 complete sentences with no word cap.",
    },
    {
        "id": "old_8_to_12_hashtag_schema",
        "pattern": r"(?i)(8\s*(?:-|to)\s*12\s+(?:authorized\s+)?hashtags|hashtags_count_not_8_to_12)",
        "files": ["AGENTS.md", "START_HERE.md", "CODEX_STORY_PLANNING_PROMPT.md", "FIXED_DELIVERY_FLOW.md", "scripts/local_final_copy_reconcile.py"],
        "severity": "blocking",
        "message": "Current contract expects no more than 5 popular authorized hashtags for formal publish copy.",
    },
    {
        "id": "legacy_watch_full_episode_output",
        "pattern": r"(?i)Watch FULL EPISODE\s*[:\-]>",
        "files": ["scripts/local_final_copy_reconcile.py", "scripts/deliver_accounts.py"],
        "severity": "warning",
        "message": "Legacy direct-link output should not be used for current formal publish copy.",
    },
    {
        "id": "generic_fallback_redirect",
        "pattern": r"(?i)(the twist everyone is waiting for|changes everything)",
        "files": ["scripts/local_final_copy_reconcile.py", "scripts/deliver_accounts.py"],
        "severity": "warning",
        "message": "Generic fallback language weakens account/cut-specific gossip copy.",
    },
    {
        "id": "ffmpeg_emergency_stitching_for_formal_outputs",
        "pattern": r"(?is)(ffmpeg|FFMPEG|libx264|concat\.txt|ass_filter|subtitles=|ASS_HEADER|burned)",
        "files": ["maintenance/legacy_rules_quarantine/forbidden_formal_paths/repair_outputs_with_burned_elements.py"],
        "severity": "blocking",
        "message": "Formal output repair must not use FFmpeg concat/burn-in emergency stitching; rerun Jianying delivery gates instead.",
    },
    {
        "id": "synthetic_hook_or_plan_repair",
        "pattern": r"(?is)(safe_hook|hook_fallback_eps|Exclusive repaired hook|synthetic account variants|first_3s_hook_score.*88)",
        "files": ["maintenance/legacy_rules_quarantine/forbidden_formal_paths/repair_new_drama_video04_candidates_and_plan.py"],
        "severity": "blocking",
        "message": "Formal plan repair must not fabricate hooks/evidence or use hardcoded fallback episodes; regenerate valid local-model candidates.",
    },
    {
        "id": "disabled_b_roll_overlay_recommendation",
        "pattern": r"(?i)B-roll overlay (?:is|remains) disabled",
        "files": [
            "AGENTS.md",
            "START_HERE.md",
            "FORMAL_PRODUCTION_CONTRACT.md",
            "FIXED_DELIVERY_FLOW.md",
            "configs/eight_account_experiment_rules.json",
            "scripts/deliver_accounts.py",
        ],
        "severity": "blocking",
        "message": "Current contract restores one silent low-opacity video_b_pool overlay per account.",
    },
    {
        "id": "removed_dynamic_neon_effect_active",
        "pattern": r"(?i)four accepted Jianying effects remain enabled|four Jianying effects remain enabled",
        "files": [
            "AGENTS.md",
            "START_HERE.md",
            "FORMAL_PRODUCTION_CONTRACT.md",
            "FIXED_DELIVERY_FLOW.md",
            "scripts/formal_jianying_dedupe.py",
            "scripts/deliver_accounts.py",
        ],
        "severity": "blocking",
        "message": "The Dynamic Neon effect was removed; use three shared effects plus one account-specific border.",
    },
]


def read_contract() -> dict[str, Any]:
    if not CONTRACT.exists():
        return {}
    return json.loads(CONTRACT.read_text(encoding="utf-8-sig"))


def iter_target_files(include_legacy: bool = False) -> list[Path]:
    if include_legacy:
        # Generated plans, render jobs, QA output, rollback copies, and media
        # workspaces are evidence/artifacts rather than rule sources. Scanning
        # them recursively causes audit reports to re-ingest prior reports and
        # multiplies the same historical warning thousands of times.
        ex = {
            ".git",
            "__pycache__",
            ".venv",
            "node_modules",
            "qa_reports",
            "rollback_snapshots",
            "codex_plans",
            "render_jobs",
            "ai_assists",
            "workdir",
            "temp",
            "claw_packets",
        }
        return [p for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in {".py", ".md", ".json", ".txt"} and not any(part in ex for part in p.parts)]
    return [ROOT / item for item in DEFAULT_ACTIVE_FILES if (ROOT / item).exists()]


def audit(include_legacy: bool = False) -> dict[str, Any]:
    read_contract()  # Fail early if malformed.
    files = iter_target_files(include_legacy)
    issues: list[dict[str, Any]] = []
    for rule in RULES:
        active = {str(path.relative_to(ROOT)).replace("\\", "/") for path in files if path.is_relative_to(ROOT)}
        declared_targets = {str(item).replace("\\", "/") for item in rule["files"]}
        targets = files if include_legacy else [
            ROOT / f for f in rule["files"] if f in active and (ROOT / f).exists()
        ]
        rx = re.compile(rule["pattern"])
        for path in targets:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except Exception as exc:
                issues.append({"rule_id": "file_read_failed", "severity": "warning", "file": str(path), "error": str(exc)})
                continue
            for line_no, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    rel = str(path.relative_to(ROOT)).replace("\\", "/") if path.is_relative_to(ROOT) else str(path)
                    severity = rule["severity"]
                    # Full-repository mode is diagnostic. A match is blocking only
                    # when that rule explicitly declares the file as a production
                    # target. This prevents prohibition text, the auditor's own
                    # regexes, historical records, and inspection-only tools from
                    # being misclassified as active production drift.
                    if include_legacy and (
                        rel.startswith("maintenance/legacy_rules_quarantine/")
                        or rel not in declared_targets
                    ):
                        severity = "warning"
                    issues.append({
                        "rule_id": rule["id"],
                        "severity": severity,
                        "file": rel,
                        "line": line_no,
                        "message": rule["message"],
                        "text": line.strip()[:240],
                    })
    blocking = [i for i in issues if i.get("severity") == "blocking"]
    return {
        "status": "passed" if not blocking else "failed",
        "contract": str(CONTRACT).replace("\\", "/"),
        "include_legacy": include_legacy,
        "checked_file_count": len(files),
        "issue_count": len(issues),
        "blocking_count": len(blocking),
        "legacy_warning_count": len([i for i in issues if i.get("severity") == "warning"]),
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit active production rules/prompts for drift from formal_production_contract.json")
    parser.add_argument("--include-legacy", action="store_true", help="Also scan old plans/render jobs/history. Advisory only; noisy by design.")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    result = audit(args.include_legacy)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
