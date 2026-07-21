from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from production_contract import current_contract_version


ROOT = Path(__file__).resolve().parents[1]
CERTIFICATION_VERSION = "2026-07-18-cliffhanger-gradient-certification-v2"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalized_accounts(value: Any) -> list[str]:
    if isinstance(value, str):
        value = [item.strip() for item in value.split(",") if item.strip()]
    if not isinstance(value, list):
        return []
    return sorted({str(item).strip() for item in value if str(item).strip()})


def validate_plan_topology(
    plan: dict[str, Any],
    requested_accounts: list[str],
    selected_video_ids: list[str],
) -> dict[str, Any]:
    """Validate the canonical base-video + account-variant plan topology.

    One drama/video id is represented exactly once at the top level. account_01
    is the base edit; every other requested account is represented exactly once
    by an approved_account_variants entry. Models may not emit 8xN duplicated
    top-level video blocks.
    """

    issues: list[str] = []
    selected = set(selected_video_ids)
    requested = set(requested_accounts)
    videos = plan.get("videos")
    if not isinstance(videos, list):
        return {
            "status": "failed",
            "expected_base_video_count": len(selected),
            "actual_base_video_count": 0,
            "expected_pair_count": len(selected) * len(requested),
            "covered_pair_count": 0,
            "issues": ["plan:videos_must_be_array"],
        }

    selected_rows = [
        item
        for item in videos
        if isinstance(item, dict) and str(item.get("video_id") or "") in selected
    ]
    ids = [str(item.get("video_id") or "") for item in selected_rows]
    for video_id in sorted(selected):
        count = ids.count(video_id)
        if count == 0:
            issues.append(f"{video_id}:base_video_missing")
        elif count > 1:
            issues.append(f"{video_id}:duplicate_top_level_base_video_count_{count}")

    covered: set[tuple[str, str]] = set()
    for base in selected_rows:
        video_id = str(base.get("video_id") or "")
        top_account = str(base.get("account_id") or "").strip()
        if top_account and top_account != "account_01":
            issues.append(
                f"{video_id}:top_level_account_id_{top_account}_forbidden_use_approved_account_variants"
            )
        if "account_01" in requested:
            covered.add(("account_01", video_id))

        seen_variant_accounts: set[str] = set()
        variants = base.get("approved_account_variants")
        if variants is None:
            variants = []
        if not isinstance(variants, list):
            issues.append(f"{video_id}:approved_account_variants_must_be_array")
            continue
        for index, variant in enumerate(variants, start=1):
            if not isinstance(variant, dict):
                issues.append(f"{video_id}:variant_{index}_must_be_object")
                continue
            intended = _normalized_accounts(variant.get("intended_account_ids"))
            if not intended:
                issues.append(f"{video_id}:variant_{index}_intended_account_ids_missing")
                continue
            for account_id in intended:
                if account_id == "account_01":
                    issues.append(f"{video_id}:variant_{index}_account_01_must_use_base")
                    continue
                if account_id in seen_variant_accounts:
                    issues.append(f"{video_id}:{account_id}:duplicate_variant_coverage")
                seen_variant_accounts.add(account_id)
                if account_id in requested:
                    covered.add((account_id, video_id))

    expected_pairs = {
        (account_id, video_id)
        for account_id in requested_accounts
        for video_id in selected_video_ids
    }
    for account_id, video_id in sorted(expected_pairs - covered):
        issues.append(f"{account_id}:{video_id}:editorial_plan_pair_missing")
    for account_id, video_id in sorted(covered - expected_pairs):
        issues.append(f"{account_id}:{video_id}:unexpected_editorial_plan_pair")

    return {
        "status": "passed" if not issues else "failed",
        "expected_base_video_count": len(selected),
        "actual_base_video_count": len(selected_rows),
        "expected_pair_count": len(expected_pairs),
        "covered_pair_count": len(covered & expected_pairs),
        "issues": issues,
    }


def current_input_fingerprints(plan: dict[str, Any]) -> dict[str, str]:
    drama = str(plan.get("drama_folder_name") or "").strip()
    local_root = ROOT / "ai_assists" / "local_model" / drama
    paths = {
        "formal_contract_sha256": ROOT / "configs" / "formal_production_contract.json",
        "local_model_candidate_sha256": local_root / "story_publish_candidates.json",
        "selection_input_sha256": local_root / "subtitle_evidence.jsonl",
        "allocation_manifest_sha256": local_root / "allocation_manifest.json",
    }
    result: dict[str, str] = {}
    for key, path in paths.items():
        result[key] = _sha256(path) if path.is_file() else ""
    return result


def certification_is_current(
    plan: dict[str, Any],
    requested_accounts: list[str],
    selected_video_ids: list[str],
) -> tuple[bool, list[str]]:
    issues: list[str] = []
    cert = plan.get("gate_certification")
    if not isinstance(cert, dict):
        return False, ["plan:gate_certification_missing"]
    if cert.get("status") != "passed":
        issues.append("plan:gate_certification_not_passed")
    if cert.get("certification_version") != CERTIFICATION_VERSION:
        issues.append("plan:gate_certification_version_mismatch")
    if cert.get("contract_version") != current_contract_version():
        issues.append("plan:gate_certification_contract_version_mismatch")
    if _normalized_accounts(cert.get("requested_accounts")) != _normalized_accounts(requested_accounts):
        issues.append("plan:gate_certification_account_scope_mismatch")
    if sorted(str(item) for item in cert.get("selected_video_ids", []) or []) != sorted(
        str(item) for item in selected_video_ids
    ):
        issues.append("plan:gate_certification_video_scope_mismatch")
    recorded = cert.get("input_fingerprints")
    actual = current_input_fingerprints(plan)
    if not isinstance(recorded, dict):
        issues.append("plan:gate_certification_input_fingerprints_missing")
    else:
        for key, value in actual.items():
            if not value or str(recorded.get(key) or "") != value:
                issues.append(f"plan:gate_certification_{key}_stale")
    topology = validate_plan_topology(plan, requested_accounts, selected_video_ids)
    issues.extend(topology["issues"])
    return not issues, issues


def build_certification(
    plan: dict[str, Any],
    requested_accounts: list[str],
    selected_video_ids: list[str],
    *,
    certified_at: str,
    checks: dict[str, Any],
) -> dict[str, Any]:
    return {
        "status": "passed",
        "certification_version": CERTIFICATION_VERSION,
        "contract_version": current_contract_version(),
        "certified_at": certified_at,
        "requested_accounts": _normalized_accounts(requested_accounts),
        "selected_video_ids": sorted(str(item) for item in selected_video_ids),
        "input_fingerprints": current_input_fingerprints(plan),
        "checks": checks,
        "authority": "deterministic_local_gates_not_model_self_declaration",
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)
