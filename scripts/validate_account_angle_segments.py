#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from production_contract import generate_short_video_ids
ROOT = Path(__file__).resolve().parents[1]
VIDEO_IDS = generate_short_video_ids(3)

ANGLE_HINTS = {
    "heroine_humiliation_counterattack": ["humiliation", "counterattack", "slap", "insult", "fight back", "revenge", "public"],
    "male_regret_truth_discovery": ["regret", "truth", "realize", "discover", "sorry", "too late"],
    "hidden_identity_reveal": ["identity", "reveal", "duke", "heiress", "princess", "secret", "father", "bloodline"],
    "antagonist_public_face_slap": ["mistress", "antagonist", "face-slap", "apologize", "exposed", "public", "humiliate"],
    "evidence_document_clue": ["evidence", "document", "proof", "file", "letter", "contract", "recording", "necklace", "diagnosis", "receipt"],
    "family_power_order_pressure": ["family", "father", "duke", "king", "prince", "guards", "power", "order", "bloodline", "house"],
    "betrayal_emotional_pain": ["betrayal", "pain", "hurt", "bleeding", "abandoned", "left", "heart", "tears"],
    "high_energy_reversal_montage": ["reversal", "exposed", "payback", "comeback", "montage", "chaos", "turns", "shocked"],
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def account_angles() -> dict[str, str]:
    path = ROOT / "configs" / "eight_account_experiment_rules.json"
    try:
        data = load_json(path)
        return {str(k): str(v) for k, v in (data.get("account_angles") or {}).items()}
    except Exception:
        return {}


def norm(s: Any) -> str:
    return " ".join(str(s or "").strip().split())


def get_angle(item: dict[str, Any]) -> str:
    for key in ("account_angle", "angle", "story_angle", "viewing_angle"):
        value = norm(item.get(key))
        if value:
            return value
    return ""


def evidence_text(item: dict[str, Any]) -> str:
    parts: list[str] = []
    ev = item.get("account_angle_evidence")
    if isinstance(ev, dict):
        for key in ("subtitle_or_visual_evidence", "why_this_segment_matches_account_angle", "subtitle_quote", "visual_evidence", "required_angle"):
            parts.append(norm(ev.get(key)))
    elif isinstance(ev, str):
        parts.append(norm(ev))
    for key in ("subtitle_or_visual_evidence", "why_this_segment_matches_account_angle", "subtitle_quote", "visual_evidence", "selection_reason", "reason", "purpose", "facebook_description", "pinned_comment"):
        parts.append(norm(item.get(key)))
    # Segment text snippets are also acceptable evidence if present.
    for seg in item.get("segments", []) or []:
        if isinstance(seg, dict):
            for key in ("subtitle", "text", "dialogue", "reason", "visual_context"):
                parts.append(norm(seg.get(key)))
    return "\n".join(p for p in parts if p)


def collect_candidates(plan: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for item in plan.get("video_plan_candidates", []) or []:
        if isinstance(item, dict):
            copy = dict(item)
            copy.setdefault("_source", "video_plan_candidates")
            candidates.append(copy)
    # Codex final plans usually have base videos plus approved_account_variants.
    for video in plan.get("videos", []) or plan.get("video_plans", []) or []:
        if not isinstance(video, dict):
            continue
        video_id = norm(video.get("video_id"))
        base = dict(video)
        base.setdefault("account_id", "account_01")
        base.setdefault("video_id", video_id)
        base.setdefault("_source", "videos.base")
        candidates.append(base)
        for av in video.get("approved_account_variants", []) or []:
            if isinstance(av, dict):
                intended = av.get("intended_account_ids") or av.get("account_ids") or []
                if isinstance(intended, str):
                    intended = [part.strip() for part in intended.split(",") if part.strip()]
                if not intended:
                    intended = [av.get("account_id") or av.get("target_account_id") or av.get("account")]
                for intended_account in intended:
                    if not intended_account:
                        continue
                    copy = dict(av)
                    copy["account_id"] = str(intended_account)
                    copy.setdefault("video_id", video_id)
                    copy.setdefault("_source", "approved_account_variants")
                    candidates.append(copy)
    return candidates


def validate(plan_path: Path, accounts: list[str], video_ids: list[str], strict: bool = False) -> dict[str, Any]:
    plan = load_json(plan_path)
    expected_angles = account_angles()
    candidates = collect_candidates(plan)
    by_pair: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in candidates:
        account_id = norm(item.get("account_id"))
        video_id = norm(item.get("video_id"))
        if account_id and video_id:
            by_pair.setdefault((account_id, video_id), []).append(item)
    issues: list[str] = []
    warnings: list[str] = []
    details: list[dict[str, Any]] = []
    selected_by_pair: dict[tuple[str, str], dict[str, Any]] = {}
    for account_id in accounts:
        required_angle = expected_angles.get(account_id, "")
        for video_id in video_ids:
            pair_items = by_pair.get((account_id, video_id), [])
            prefix = f"{account_id}:{video_id}"
            if not pair_items:
                issues.append(f"{prefix}:missing_account_video_candidate")
                continue
            item = pair_items[0]
            selected_by_pair[(account_id, video_id)] = item
            declared = get_angle(item)
            text = evidence_text(item)
            has_evidence_object = bool(item.get("account_angle_evidence")) or ("why_this_segment_matches_account_angle" in item and "subtitle_or_visual_evidence" in item)
            hint_hits = []
            for kw in ANGLE_HINTS.get(required_angle, []):
                if re.search(rf"\b{re.escape(kw)}\b", text, re.I):
                    hint_hits.append(kw)
            if required_angle and declared and declared != required_angle:
                issues.append(f"{prefix}:account_angle_mismatch_expected_{required_angle}_got_{declared}")
            elif required_angle and not declared:
                msg = f"{prefix}:account_angle_missing_expected_{required_angle}"
                (issues if strict else warnings).append(msg)
            if not has_evidence_object:
                msg = f"{prefix}:account_angle_evidence_missing"
                (issues if strict else warnings).append(msg)
            if required_angle and not hint_hits and text:
                warnings.append(f"{prefix}:account_angle_evidence_keyword_weak_expected_{required_angle}")
            details.append({
                "account_id": account_id,
                "video_id": video_id,
                "required_angle": required_angle,
                "declared_angle": declared,
                "has_evidence_object": has_evidence_object,
                "keyword_hits": hint_hits,
                "source": item.get("_source", "unknown"),
            })
    # Segment-overlap audit: account angle evidence prevents pure copywriting
    # disguise, while this catches the actual editing problem of many accounts
    # reusing nearly the same source time ranges.
    def seg_ranges(item: dict[str, Any]) -> list[tuple[str, float, float]]:
        ranges: list[tuple[str, float, float]] = []
        for seg in item.get("segments", []) or []:
            if not isinstance(seg, dict):
                continue
            ep = str(seg.get("episode_id", "") or seg.get("episode", "") or "").strip()
            try:
                start = float(seg.get("local_start_seconds", seg.get("start_seconds", 0)) or 0)
                end = float(seg.get("local_end_seconds", seg.get("end_seconds", 0)) or 0)
            except (TypeError, ValueError):
                continue
            if ep and end > start:
                ranges.append((ep, start, end))
        return ranges

    def overlap_seconds(left: list[tuple[str, float, float]], right: list[tuple[str, float, float]]) -> float:
        total = 0.0
        for ep1, s1, e1 in left:
            for ep2, s2, e2 in right:
                if ep1 == ep2:
                    total += max(0.0, min(e1, e2) - max(s1, s2))
        return total

    def declared_reuse(item: dict[str, Any]) -> bool:
        cr = item.get("controlled_reuse")
        if isinstance(cr, dict):
            return cr.get("enabled") is True and bool(str(cr.get("reason", "")).strip())
        return bool(item.get("controlled_reuse_declared"))

    overlap_reports: list[dict[str, Any]] = []
    for video_id in video_ids:
        for left_index, left_account in enumerate(accounts):
            left_item = selected_by_pair.get((left_account, video_id))
            if not left_item:
                continue
            left_ranges = seg_ranges(left_item)
            left_total = sum(e - s for _ep, s, e in left_ranges)
            for right_account in accounts[left_index + 1:]:
                right_item = selected_by_pair.get((right_account, video_id))
                if not right_item:
                    continue
                right_ranges = seg_ranges(right_item)
                right_total = sum(e - s for _ep, s, e in right_ranges)
                shorter = min(left_total, right_total)
                if shorter <= 0:
                    continue
                ov = overlap_seconds(left_ranges, right_ranges)
                ratio = ov / shorter
                if ratio >= 0.55:
                    report = {
                        "video_id": video_id,
                        "left_account": left_account,
                        "right_account": right_account,
                        "overlap_seconds": round(ov, 2),
                        "overlap_ratio_of_shorter": round(ratio, 3),
                        "controlled_reuse_declared": declared_reuse(left_item) or declared_reuse(right_item),
                    }
                    overlap_reports.append(report)
                    msg = (
                        f"{left_account}:{right_account}:{video_id}:segment_overlap_ratio_"
                        f"{ratio:.2f}_seconds_{ov:.2f}"
                    )
                    if report["controlled_reuse_declared"]:
                        warnings.append(msg + ":controlled_reuse_declared")
                    else:
                        suffix = ":controlled_reuse_missing"
                        (issues if strict else warnings).append(msg + suffix)
    return {
        "status": "passed" if not issues else "failed",
        "strict": strict,
        "plan_path": str(plan_path).replace("\\", "/"),
        "accounts": accounts,
        "video_ids": video_ids,
        "issue_count": len(issues),
        "warning_count": len(warnings),
        "issues": issues,
        "warnings": warnings[:200],
        "overlap_reports": overlap_reports,
        "details": details,
    }


def parse_csv(value: str, default: list[str]) -> list[str]:
    if not value:
        return default
    return [part.strip() for part in value.split(",") if part.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate account-angle evidence for formal account/video plans.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--accounts", default="")
    parser.add_argument("--video-ids", default="")
    parser.add_argument("--strict", action="store_true", help="Missing angle/evidence is blocking for new formal plans.")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    angles = account_angles()
    accounts = parse_csv(args.accounts, list(angles.keys()) or [f"account_{i:02d}" for i in range(1, 9)])
    video_ids = parse_csv(args.video_ids, VIDEO_IDS)
    result = validate(Path(args.plan), accounts, video_ids, args.strict)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
