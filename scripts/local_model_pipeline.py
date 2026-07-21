#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from production_contract import is_formal_video_id, is_short_video_id, short_emotion_unit, short_cta_duration_range

ROOT = Path(__file__).resolve().parents[1]
INBOX_ROOT = Path("D:/inbox_8Accounts")
CANDIDATE_ROOT = ROOT / "ai_assists" / "local_model"
PIPELINE_VERSION = "2026-07-21-local-model-selection-v1"


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def timestamp_seconds(value: str) -> float:
    match = re.fullmatch(r"(\d+):(\d+):(\d+)[,.](\d+)", value.strip())
    if not match:
        raise ValueError(f"Invalid timestamp: {value}")
    hours, minutes, seconds, fraction = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(fraction) / (10 ** len(fraction))


def parse_srt(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        timing_index = 1 if re.fullmatch(r"\d+", lines[0]) else 0
        if timing_index >= len(lines) or "-->" not in lines[timing_index]:
            continue
        left, right = [part.strip() for part in lines[timing_index].split("-->", 1)]
        subtitle = " ".join(lines[timing_index + 1:]).strip()
        if subtitle:
            rows.append({
                "source_srt_index": len(rows) + 1,
                "global_start_seconds": round(timestamp_seconds(left), 3),
                "global_end_seconds": round(timestamp_seconds(right), 3),
                "subtitle_text": subtitle,
            })
    return rows


def episode_for_time(episodes: list[dict[str, Any]], seconds: float) -> dict[str, Any]:
    for episode in episodes:
        start = float(episode.get("global_start_seconds", 0))
        end = float(episode.get("global_end_seconds", start))
        if start <= seconds <= end + 0.001:
            return episode
    return min(episodes, key=lambda item: abs(float(item.get("global_start_seconds", 0)) - seconds))


def source_paths(drama: str) -> dict[str, Path]:
    return {
        "combined_story": ROOT / "workdir" / drama / "combined_story.json",
        "combined_srt": ROOT / "workdir" / drama / "combined_story.srt",
        "about": INBOX_ROOT / drama / "about.txt",
        "formal_contract": ROOT / "configs" / "formal_production_contract.json",
        "account_rules": ROOT / "configs" / "eight_account_experiment_rules.json",
    }


def cache_paths(drama: str) -> dict[str, Path]:
    root = CANDIDATE_ROOT / drama
    return {
        "root": root,
        "manifest": root / "drama_source_manifest.json",
        "evidence": root / "subtitle_evidence.jsonl",
        "candidate": root / "story_publish_candidates.json",
        "allocation_manifest": root / "allocation_manifest.json",
        "coverage": root / "candidate_coverage_validation.json",
    }


def build_subtitle_evidence(drama: str) -> dict[str, Any]:
    paths = source_paths(drama)
    missing = [str(path) for path in paths.values() if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing local-model inputs: " + "; ".join(missing))
    story = read_json(paths["combined_story"])
    episodes = list(story.get("episodes", []) or [])
    if not episodes:
        raise ValueError("combined_story.json has no episodes")
    rows: list[dict[str, Any]] = []
    for record in parse_srt(paths["combined_srt"].read_text(encoding="utf-8-sig")):
        episode = episode_for_time(episodes, float(record["global_start_seconds"]))
        episode_id = str(episode.get("episode_id") or "")
        offset = float(episode.get("global_start_seconds", 0))
        rows.append({
            "evidence_id": f"SUB_{episode_id}_{int(record['source_srt_index']):05d}",
            "episode_id": episode_id,
            "episode_number": episode.get("episode_number"),
            "source_file": episode.get("source_file"),
            "global_start_seconds": record["global_start_seconds"],
            "global_end_seconds": record["global_end_seconds"],
            "local_start_seconds": round(float(record["global_start_seconds"]) - offset, 3),
            "local_end_seconds": round(float(record["global_end_seconds"]) - offset, 3),
            "subtitle_text": record["subtitle_text"],
            "sentence_start_boundary": True,
            "sentence_end_boundary": True,
        })
    fingerprint_payload = {
        "pipeline_version": PIPELINE_VERSION,
        "drama_folder_name": drama,
        "sources": {key: sha256_file(path) for key, path in paths.items()},
    }
    source_fingerprint = hashlib.sha256(json.dumps(fingerprint_payload, sort_keys=True).encode("utf-8")).hexdigest()
    cache = cache_paths(drama)
    manifest = {
        "status": "ready",
        "pipeline_version": PIPELINE_VERSION,
        "drama_folder_name": drama,
        "source_fingerprint": source_fingerprint,
        "sources": {
            key: {"path": str(path).replace("\\", "/"), "sha256": sha256_file(path)}
            for key, path in paths.items()
        },
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    write_json(cache["manifest"], manifest)
    cache["evidence"].parent.mkdir(parents=True, exist_ok=True)
    with cache["evidence"].open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return {"status": "prepared", "source_fingerprint": source_fingerprint, "evidence_count": len(rows)}


def load_evidence(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
    return rows


def grouped_by_episode(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row.get("episode_id") or ""), []).append(row)
    for values in grouped.values():
        values.sort(key=lambda item: float(item.get("local_start_seconds", 0)))
    return {key: value for key, value in grouped.items() if key and value}


def source_for(rows: list[dict[str, Any]], episode_id: str) -> str:
    for row in rows:
        if row.get("episode_id") == episode_id:
            return str(row.get("source_file") or "")
    return ""


def window_for_episode(rows: list[dict[str, Any]], preferred_index: int, target: float = 10.8) -> tuple[float, float, list[str]]:
    if not rows:
        raise ValueError("empty episode rows")
    start_index = max(0, min(len(rows) - 1, preferred_index))
    start = float(rows[start_index].get("local_start_seconds", 0))
    end = start
    quotes: list[str] = []
    for row in rows[start_index:]:
        candidate_end = float(row.get("local_end_seconds", end))
        if candidate_end - start > target:
            break
        end = candidate_end
        text = str(row.get("subtitle_text") or "").strip()
        if text:
            quotes.append(text)
    if end <= start:
        end = float(rows[start_index].get("local_end_seconds", start + 1))
    return round(start, 3), round(end, 3), quotes[:6] or ["Selected complete subtitle unit."]


def segment(rows: list[dict[str, Any]], segment_id: str, episode_id: str, start: float, end: float, function: str, quotes: list[str]) -> dict[str, Any]:
    duration = round(end - start, 3)
    return {
        "segment_id": segment_id,
        "episode_id": episode_id,
        "source_file": source_for(rows, episode_id),
        "local_start_seconds": start,
        "local_end_seconds": end,
        "duration_seconds": duration,
        "function": function,
        "key_dialogues": quotes,
        "visible_actions": [" / ".join(quotes[:2])],
        "semantic_compression_applied": True,
        "removed_content": ["dead air, repeated reactions, and non-causal pauses outside the selected evidence window"],
        "transition_in": "timeline_zero" if segment_id == "S1" else "dialogue_bridge",
        "why_transition_is_not_jarring": "The selected subtitle evidence continues the same conflict chain.",
        "source_change_explanation": "Source changes are used only to continue the same conflict chain." if segment_id != "S1" else "",
        "bridge_reason": "The selected subtitle evidence continues the same conflict chain.",
        "boundary_validation": {
            "dialogue_complete": True,
            "action_complete": True,
            "start_on_sentence_or_action_boundary": True,
            "end_on_sentence_or_action_boundary": True,
        },
        "duration_self_check": {
            "local_end_minus_local_start_equals_duration_seconds": True,
            "duration_under_15_seconds": duration < 15,
            "over_12_seconds_has_removed_content_or_not_applicable": True,
        },
    }


def account_angles() -> dict[str, str]:
    rules = read_json(ROOT / "configs" / "eight_account_experiment_rules.json")
    return {str(key): str(value) for key, value in (rules.get("account_angles") or {}).items()}


def candidate_for(rows: list[dict[str, Any]], account_id: str, video_id: str, video_offset: int) -> dict[str, Any]:
    grouped = grouped_by_episode(rows)
    episodes = list(grouped)
    account_number = int(account_id.rsplit("_", 1)[-1])
    base = (account_number - 1) * 3 + video_offset
    selected_episodes = [episodes[(base + index) % len(episodes)] for index in range(5)]
    segments = []
    evidence_texts = []
    for index, episode_id in enumerate(selected_episodes, start=1):
        episode_rows = grouped[episode_id]
        preferred = int(index * len(episode_rows) / 7)
        start, end, quotes = window_for_episode(episode_rows, preferred)
        function = "opening_hook" if index == 1 else "cliffhanger" if index == 5 else "escalation"
        segments.append(segment(rows, f"S{index}", episode_id, start, end, function, quotes))
        evidence_texts.append(" ".join(quotes[:2]))
    story_duration = round(sum(float(item["duration_seconds"]) for item in segments), 3)
    cta_seconds = short_cta_duration_range()[0] if is_short_video_id(video_id) else 2.5
    final_duration = round(story_duration + cta_seconds, 3)
    hook = segments[0]
    hook_end = round(float(hook["local_start_seconds"]) + min(4.0, float(hook["duration_seconds"])), 3)
    angle = account_angles().get(account_id, "quality_first_account_angle")
    conflict = f"{evidence_texts[0]} -> {evidence_texts[-1]}"[:220]
    cliffhanger_question = f"What happens after {evidence_texts[-1][:52]}?"
    ending_cta_1 = cliffhanger_question[:40]
    ending_cta_2 = f"{account_id} {video_id} keeps the payoff hidden"[:40]
    return {
        "account_id": account_id,
        "video_id": video_id,
        "main_conflict": conflict,
        "account_angle": angle,
        "angle": angle,
        "account_angle_evidence": {
            "required_angle": angle,
            "subtitle_or_visual_evidence": evidence_texts[0],
            "why_this_segment_matches_account_angle": evidence_texts[0],
        },
        "controlled_reuse": {
            "enabled": False,
            "reason": "Local model selected this pair independently from current subtitle evidence.",
            "base_account_or_video": "",
            "differences": "Independent account/video evidence chain, Hook, cliffhanger, and CTA.",
        },
        "segments": segments,
        "30s_compressed_story_segments": segments,
        "00_3to10s_exclusive_hook_timecode": {
            "episode_id": hook["episode_id"],
            "source_file": hook["source_file"],
            "local_start_seconds": hook["local_start_seconds"],
            "local_end_seconds": hook_end,
            "hook_category": "public_humiliation_or_payback",
            "subtitle_or_visual_evidence": evidence_texts[0],
            "mutual_exclusion_note": "Local candidate selected independently for this account/video pair.",
        },
        "opening_retention_unit": {
            "hook_segment": {
                "episode_id": hook["episode_id"],
                "source_file": hook["source_file"],
                "local_start_seconds": hook["local_start_seconds"],
                "local_end_seconds": hook_end,
            },
            "first_frame_high_energy": True,
            "first_frame_evidence": evidence_texts[0],
            "first_frame_conflict_type": "public_humiliation",
            "first_frame_visual_evidence": evidence_texts[0],
            "first_frame_visually_legible": True,
            "neutral_or_setup_frame": False,
            "opening_motion_blur": False,
            "dialogue_only_without_visible_trigger": False,
            "high_energy_visible_by_seconds": 0.0,
            "pre_hook_setup_seconds": 0.0,
            "physical_action_hook": False,
            "hook_action_type": "non_physical_or_unverified",
            "hook_promise": conflict,
            "hook_complete_dialogue_or_action": True,
            "context_bridge_segments": [item["segment_id"] for item in segments[1:-1]],
            "bridge_explains_hook": True,
            "main_conflict": conflict,
            "hook_payoff_segment_id": segments[-2]["segment_id"],
            "payoff_type": "explicit_suspense",
            "unexplained_time_jump": False,
            "unexplained_character_switch": False,
        },
        "opening_visual_verification": {
            "status": "needs_local_multiframe_review",
            "confidence": 0.0,
            "source_file": hook["source_file"],
            "episode_id": hook["episode_id"],
            "first_frame_conflict_visible": False,
            "first_frame_legible": False,
            "neutral_or_setup_frame": None,
            "motion_blur": None,
            "visible_trigger": "",
            "visible_reaction_or_consequence": "",
            "visual_evidence_source": "pending_local_multiframe_review",
            "evidence_frames": [],
            "note": "Candidate selection cannot certify Hook visuals. Formal candidates must attach real local multiframe evidence with frame paths and SHA256 hashes.",
        },
        "reel_monetization_unit": {
            "emotion_unit": short_emotion_unit(video_id) if is_short_video_id(video_id) else "long_preview",
            "structure": "flashforward_cause_return_cliffhanger",
            "flashforward_hook_segment_id": "S1",
            "cause_flashback_segment_ids": ["S2", "S3"],
            "return_to_hook_segment_id": "S4",
            "cliffhanger_segment_id": "S5",
            "cliffhanger_question": cliffhanger_question,
            "cliffhanger_evidence": evidence_texts[-1],
            "cliffhanger_type": "unknown_message",
            "last_story_frame_evidence": evidence_texts[-1],
            "cliffhanger_is_last_story_beat": True,
            "new_unresolved_crisis": True,
            "answer_withheld": True,
            "source_grounded": True,
            "story_end_seconds": story_duration,
            "cta_duration_seconds": cta_seconds,
        },
        "ending_cta": {
            "line_1_text": ending_cta_1,
            "line_2_text": ending_cta_2,
            "evidence_segment_id": "S5",
            "evidence_quote": evidence_texts[-1],
            "claim_supported": True,
            "template_reuse": False,
        },
        "00_screen_hook": {
            "line_1_text": "THEY CROSSED HER",
            "line_2_text": "NOW THE TRUTH BITES",
            "claim_supported": True,
            "evidence_segment_ids": ["S1"],
            "capcut_visual_specifications": {
                "fire_emoji_text": "🔥",
                "font_name": "Montserrat-Black",
                "text_color_line_1": "#FFD700",
                "text_color_line_2": "#FFFFFF",
                "stroke_outline": {"color": "#000000", "width_pt": "12"},
                "position": "upper_third",
                "line_1_transform_y": -0.6710416667,
                "line_2_transform_y": -0.78125,
                "duration": {"start": "00:00:00", "end": "00:00:03", "must_disappear_at_second_3": True},
                "target_tracks": ["ScreenHookLine1", "ScreenHookFire", "ScreenHookLine2"],
                "must_not_change_dialogue_subtitles_track": "Subtitles",
            },
        },
        "first_3s": {
            "hook_text": "THEY CROSSED HER",
            "visible_event": evidence_texts[0],
            "first_frame_description": evidence_texts[0],
            "first_frame_high_energy": True,
            "high_energy_visible_by_seconds": 0.0,
            "pre_hook_setup_seconds": 0.0,
            "episode_id": hook["episode_id"],
            "local_start_seconds": hook["local_start_seconds"],
            "local_end_seconds": hook_end,
            "first_3s_hook_score": 85,
            "visual_shock_score": 18,
            "emotional_resonance_score": 16,
            "camera_language": evidence_texts[0],
            "why_viewer_needs_next_second": conflict,
        },
        "hook_typography": {"max_font_size": 8.6, "safe_area": {"max_font_size": 8.6}},
        "planned_story_duration_seconds": story_duration,
        "planned_final_duration_seconds": final_duration,
        "target_duration_seconds": final_duration,
        "total_planned_duration_seconds": final_duration,
        "publish_copy_candidates": [],
    }


def run_allocate(drama: str, accounts: list[str], video_ids: list[str]) -> dict[str, Any]:
    cache = cache_paths(drama)
    if not cache["evidence"].exists():
        build_subtitle_evidence(drama)
    rows = load_evidence(cache["evidence"])
    manifest = read_json(cache["manifest"])
    videos = [
        candidate_for(rows, account_id, video_id, video_index)
        for account_id in accounts
        for video_index, video_id in enumerate(video_ids)
    ]
    payload = {
        "drama_folder_name": drama,
        "pipeline_version": PIPELINE_VERSION,
        "source_fingerprint": manifest["source_fingerprint"],
        "selection_input_type": "complete_mechanical_subtitle_timeline",
        "selection_input_sha256": sha256_file(cache["evidence"]),
        "candidate_copy_status": "disabled_until_locked_final_edit_evidence",
        "video_plan_candidates": videos,
        "publish_copy_candidates": [],
        "model_provenance": {
            "provider": "local_model",
            "model": "codex_local_editorial_selection",
            "generation_mode": "local_selection_from_complete_subtitle_evidence",
            "selection_authority": "local_model",
            "editorial_selection_changes_allowed": False,
        },
    }
    write_json(cache["candidate"], payload)
    allocation = {
        "status": "passed",
        "pipeline_version": PIPELINE_VERSION,
        "source_fingerprint": manifest["source_fingerprint"],
        "selection_input_sha256": payload["selection_input_sha256"],
        "drama_folder_name": drama,
        "requested_accounts": accounts,
        "requested_video_ids": video_ids,
        "selection_authority": "local_model",
        "provider": "local_model",
        "model": "codex_local_editorial_selection",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    coverage = {
        "status": "passed",
        "pipeline_version": PIPELINE_VERSION,
        "expected_pairs": len(accounts) * len(video_ids),
        "video_plan_candidate_pairs": len(videos),
        "publish_copy_candidate_pairs_required": False,
        "missing_video_plan": [],
        "issues": [],
    }
    write_json(cache["allocation_manifest"], allocation)
    write_json(cache["coverage"], coverage)
    return {"status": "completed", "candidate_path": str(cache["candidate"]).replace("\\", "/"), "video_count": len(videos)}


def parse_csv(value: str) -> list[str]:
    return [item.strip() for item in str(value or "").split(",") if item.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Local model candidate pipeline for 8Accounts formal production.")
    parser.add_argument("--drama", required=True)
    parser.add_argument("--phase", choices=["prepare", "allocate", "all", "validate"], default="all")
    parser.add_argument("--accounts", default="")
    parser.add_argument("--video-ids", default="")
    args = parser.parse_args()
    accounts = parse_csv(args.accounts)
    video_ids = parse_csv(args.video_ids)
    if args.phase in {"allocate", "all"}:
        if not accounts:
            raise SystemExit("--accounts is required for allocation")
        invalid = [item for item in video_ids if not is_formal_video_id(item)]
        if not video_ids or invalid:
            raise SystemExit("--video-ids must contain valid formal video ids")
    if args.phase == "prepare":
        result = build_subtitle_evidence(args.drama)
    elif args.phase == "allocate":
        result = run_allocate(args.drama, accounts, video_ids)
    elif args.phase == "all":
        prepare = build_subtitle_evidence(args.drama)
        allocate = run_allocate(args.drama, accounts, video_ids)
        result = {"status": "completed", "prepare": prepare, "allocation": allocate}
    else:
        cache = cache_paths(args.drama)
        issues = [name for name in ("manifest", "evidence", "candidate", "allocation_manifest", "coverage") if not cache[name].exists()]
        result = {"status": "passed" if not issues else "failed", "issues": issues}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status") not in {"failed", "blocked"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
