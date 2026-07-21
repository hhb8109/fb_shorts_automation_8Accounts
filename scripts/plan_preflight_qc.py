#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
import textwrap
from pathlib import Path
from typing import Any

from validate_local_candidates import validate as validate_local_candidate_file
from validate_edit_continuity import validate_plan as validate_editorial_continuity
from production_contract import generate_short_video_ids, is_formal_video_id, formal_video_kind
from formal_plan_schema import validate_plan_topology


VIDEO_IDS = generate_short_video_ids(3)

DANGLING_OUTLINE_ENDINGS = {
    "a", "an", "the", "and", "or", "but", "to", "of", "for", "from",
    "with", "without", "by", "at", "in", "on", "into", "as", "than",
    "then", "that", "which", "who", "whose", "her", "his", "their",
}


def complete_viral_outline(text: str) -> bool:
    words = re.findall(r"[A-Za-z0-9]+(?:['鈥?][A-Za-z0-9]+)?", text or "")
    if not (8 <= len(words) <= 50):
        return False
    if not re.search(r"[.!?]\s*$", text or ""):
        return False
    return words[-1].lower() not in DANGLING_OUTLINE_ENDINGS


def portrait_line_count(text: str, width: int) -> int:
    clean = re.sub(r"\s+", " ", text or "").strip()
    return len(textwrap.wrap(clean, width=width, break_long_words=False, break_on_hyphens=False))

MIN_HOOK_SCORE = 80
MIN_VISUAL_SHOCK = 18
MIN_EMOTION = 15
MIN_SOURCE_TRANSFORM = 75
MIN_PLOT_RESTRUCTURE = 3
MIN_RETENTION_BEATS = {
    "01_part1_hook": 3,
    "02_part2_relationship_emotion": 3,
    "03_part3_truth_clue": 3,
    "04_long_conversion_preview": 8,
    "05_narrated_highlight": 4,
}
CUT_SAFETY_REMAINING_SPEECH_SECONDS = 0.25
GENERIC_TEMPLATE_TEXTS = {
    "SHE DID NOT BEG SHE CHOSE POWER",
    "THE INSULT BECAME EVIDENCE",
    "THEY LAUGHED FIRST THEN THEY FROZE",
    "ONE MISTAKE CHANGED EVERYTHING",
    "THE QUIET EXIT WAS THE WARNING",
    "THEY CHOSE THE WRONG WOMAN NOW THE TRUTH BITES",
}
MODEL_CANDIDATE_REQUIRED = True
MODEL_CANDIDATE_ROOT = Path("D:/fb_shorts_automation_8Accounts/ai_assists/local_model")
MODEL_CANDIDATE_FILE = "story_publish_candidates.json"
MODEL_COVERAGE_FILE = "candidate_coverage_validation.json"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def issue(video_id: str, field: str, message: str, repair_hint: str, severity: str = "patch") -> dict[str, str]:
    return {
        "video_id": video_id,
        "field": field,
        "issue": message,
        "repair_hint": repair_hint,
        "severity": severity,
    }


def score_value(data: dict[str, Any], field: str) -> float:
    value = data.get(field, 0)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def normalize_path(value: Any) -> str:
    return str(value or "").replace("\\", "/").lower()


def requested_accounts_for_plan(plan: dict[str, Any]) -> list[str]:
    account_scope = plan.get("account_scope")
    if isinstance(account_scope, list):
        accounts = [str(item).strip() for item in account_scope if str(item).strip()]
        if accounts:
            return accounts
    requested_count = int(plan.get("requested_account_count", 1) or 1)
    return [f"account_{index:02d}" for index in range(1, requested_count + 1)]


def combined_story_json_path(plan: dict[str, Any]) -> Path | None:
    provenance = plan.get("model_provenance", {})
    if isinstance(provenance, dict):
        for item in provenance.get("source_files_read", []) or []:
            text = str(item)
            if text.replace("\\", "/").endswith("/combined_story.json"):
                return Path(text)
    source_packet = Path(str(plan.get("source_packet_path") or ""))
    if source_packet.exists():
        try:
            packet = load_json(source_packet)
            candidate = Path(str(packet.get("combined_story_json_path") or ""))
            if candidate.exists():
                return candidate
        except Exception:
            pass
    return None


REQUIRED_COMMENT_FIELDS = [
    "debate_question",
    "team_comment",
    "reaction_comment",
    "prediction_comment",
    "character_stance_comment",
    "reply_seed",
]


def cut_safety_issues(plan: dict[str, Any], selected_video_ids: list[str] | None = None) -> list[dict[str, str]]:
    story_path = combined_story_json_path(plan)
    if story_path is None or not story_path.exists():
        return [
            issue(
                "plan",
                "combined_story.json",
                "missing_for_cut_safety",
                "Run Claw preparation and record combined_story.json before formal plan preflight.",
                "core",
            )
        ]

    try:
        story = load_json(story_path)
    except Exception as exc:
        return [
            issue(
                "plan",
                "combined_story.json",
                "unreadable_for_cut_safety",
                f"Repair combined_story.json before delivery: {exc}",
                "core",
            )
        ]

    episode_offsets_by_source = {
        normalize_path(item.get("source_file")): float(item.get("global_start_seconds", 0.0) or 0.0)
        for item in story.get("episodes", [])
        if isinstance(item, dict)
    }
    episode_offsets_by_id = {
        str(item.get("episode_id") or ""): float(item.get("global_start_seconds", 0.0) or 0.0)
        for item in story.get("episodes", [])
        if isinstance(item, dict) and item.get("episode_id")
    }
    subtitles_by_source: dict[str, list[dict[str, Any]]] = {}
    subtitles_by_episode: dict[str, list[dict[str, Any]]] = {}
    for item in story.get("subtitle_segments", []):
        if not isinstance(item, dict):
            continue
        subtitles_by_source.setdefault(normalize_path(item.get("source_file")), []).append(item)
        episode_id = str(item.get("episode_id") or "")
        if episode_id:
            subtitles_by_episode.setdefault(episode_id, []).append(item)

    issues: list[dict[str, str]] = []
    selected = set(selected_video_ids or VIDEO_IDS)
    for video in plan.get("videos", []) or []:
        if not isinstance(video, dict):
            continue
        video_id = str(video.get("video_id", "unknown"))
        if video_id not in selected:
            continue
        segment_sets = [("segments", video.get("segments", []))]
        for variant_index, variant in enumerate(video.get("approved_account_variants", []) or [], start=1):
            if isinstance(variant, dict):
                segment_sets.append((f"approved_account_variants[{variant_index}].segments", variant.get("segments", [])))
        for field_prefix, segments in segment_sets:
            if not isinstance(segments, list):
                continue
            for segment_index, segment in enumerate(segments):
                if not isinstance(segment, dict):
                    continue
                source = normalize_path(segment.get("source_file"))
                episode_id = str(segment.get("episode_id") or "")
                try:
                    local_end = float(segment.get("local_end_seconds"))
                except (TypeError, ValueError):
                    continue
                offset = episode_offsets_by_source.get(source, episode_offsets_by_id.get(episode_id, 0.0))
                subtitles = subtitles_by_source.get(source) or subtitles_by_episode.get(episode_id, [])
                for subtitle in subtitles:
                    try:
                        subtitle_start = float(subtitle.get("global_start_seconds", 0.0) or 0.0) - offset
                        subtitle_end = float(subtitle.get("global_end_seconds", 0.0) or 0.0) - offset
                    except (TypeError, ValueError):
                        continue
                    remaining = subtitle_end - local_end
                    if subtitle_start + 0.08 < local_end < subtitle_end - CUT_SAFETY_REMAINING_SPEECH_SECONDS:
                        text = re.sub(r"\s+", " ", str(subtitle.get("text", ""))).strip()
                        issues.append(
                            issue(
                                video_id,
                                f"{field_prefix}[{segment_index}].local_end_seconds",
                                "cut_inside_unfinished_subtitle",
                                (
                                    f"Move cut from {local_end:.3f}s to subtitle end {subtitle_end:.3f}s, "
                                    f"or back to the previous complete subtitle boundary. Remaining speech: "
                                    f"{remaining:.3f}s. Text: {text[:120]}"
                                ),
                                "core",
                            )
                        )
                        break
    return issues


def validate_video(video: dict[str, Any]) -> list[dict[str, str]]:
    video_id = str(video.get("video_id", "unknown"))
    issues: list[dict[str, str]] = []

    if not is_formal_video_id(video_id):
        issues.append(issue(video_id, "video_id", "unexpected_video_id", "Use short_NNN, 04_long_conversion_preview, or 05_narrated_highlight."))

    segments = video.get("segments")
    if not isinstance(segments, list) or not segments:
        issues.append(issue(video_id, "segments", "missing_segments", "Select at least one real source segment from combined_story.", "core"))
    elif not any(segment.get("key_dialogues") for segment in segments if isinstance(segment, dict)):
        issues.append(issue(video_id, "segments.key_dialogues", "missing_dialogue_evidence", "Use subtitle evidence and retain key dialogue for at least one selected segment.", "core"))
    if isinstance(segments, list) and any(
        str(segment.get("reason", "")).strip().lower().endswith(tuple(f"selected from ep{i:02d}." for i in range(1, 100)))
        for segment in segments if isinstance(segment, dict)
    ):
        issues.append(issue(video_id, "segments.reason", "generic_episode_selection_reason", "Explain the character, conflict, reveal, and why this exact time range is strong.", "core"))

    visible_text = " ".join([
        str(video.get("cover_text", "")).replace("\n", " "),
        str(video.get("top_title", "")).replace("\n", " "),
    ]).upper()
    normalized_visible_text = " ".join(visible_text.split())
    if any(template in normalized_visible_text for template in GENERIC_TEMPLATE_TEXTS):
        issues.append(issue(video_id, "cover_text/top_title", "generic_cross_drama_template", "Write drama-specific text from the selected scene and character conflict.", "core"))

    cover_text = str(video.get("cover_text", "")).replace("\n", " ").strip()
    top_title = str(video.get("top_title", "")).replace("\n", " ").strip()
    if len(cover_text) > 40 or portrait_line_count(cover_text, 20) > 2:
        issues.append(issue(video_id, "cover_text", "screen_safe_length_exceeded", "Keep cover text within 40 characters and two portrait-safe lines.", "core"))
    if len(top_title) > 72 or portrait_line_count(top_title, 24) > 3:
        issues.append(issue(video_id, "top_title", "screen_safe_length_exceeded", "Keep the opening title within 72 characters and three portrait-safe lines.", "core"))
    for index, value in enumerate(video.get("transition_texts", []) or []):
        normalized = str(value).replace("\n", " ").strip()
        if len(normalized) > 72 or portrait_line_count(normalized, 24) > 3:
            issues.append(issue(video_id, f"transition_texts[{index}]", "screen_safe_length_exceeded", "Keep transition text within 72 characters and three portrait-safe lines.", "core"))
    hook_typography = video.get("hook_typography", {})
    if isinstance(hook_typography, dict) and hook_typography:
        safe_area = hook_typography.get("safe_area", {})
        if not isinstance(safe_area, dict):
            issues.append(issue(video_id, "hook_typography.safe_area", "missing", "Record safe-area limits for local hook typography.", "core"))
        try:
            max_font_size = float(hook_typography.get("max_font_size", hook_typography.get("safe_area", {}).get("max_font_size", 0)) or 0)
        except (TypeError, ValueError):
            max_font_size = 0
        if max_font_size > 10.5:
            issues.append(issue(video_id, "hook_typography.max_font_size", "too_large", "Keep hook typography font size at or below 10.5 local Jianying scale to avoid 9:16 overflow.", "core"))
    if video_id == "05_narrated_highlight":
        narration = video.get("narration") or {}
        canonical_segments = narration.get("segments", []) if isinstance(narration, dict) else []
        if not canonical_segments and not (video.get("narration_segments") or []):
            issues.append(issue(video_id, "narration.segments", "required_voiceover_missing", "Provide at least one timed narration segment for the narrated highlight.", "core"))

    # Candidate copy is not final publish copy. Final Description,
    # Pinned Comment, hashtags, and interaction copy are validated only after
    # the account-specific Edit Job is locked and final_edit_evidence.json is
    # generated.

    first_3s = video.get("first_3s", {})
    if not isinstance(first_3s, dict):
        first_3s = {}
    if score_value(first_3s, "first_3s_hook_score") < MIN_HOOK_SCORE:
        issues.append(issue(video_id, "first_3s.first_3s_hook_score", "below_80", "Patch only the opening 3 seconds with stronger conflict camera language."))
    if score_value(first_3s, "visual_shock_score") < MIN_VISUAL_SHOCK:
        issues.append(issue(video_id, "first_3s.visual_shock_score", "below_18", "Use a visible confrontation, proof reveal, walkaway, threat, or status reversal."))
    if score_value(first_3s, "emotional_resonance_score") < MIN_EMOTION:
        issues.append(issue(video_id, "first_3s.emotional_resonance_score", "below_15", "Choose a shot with clear face reaction, humiliation, regret, shock, or defiance."))
    if not first_3s.get("why_viewer_needs_next_second"):
        issues.append(issue(video_id, "first_3s.why_viewer_needs_next_second", "missing", "Add the unresolved question created by the first 3 seconds."))
    if not first_3s.get("camera_language"):
        issues.append(issue(video_id, "first_3s.camera_language", "missing", "Describe the actual shot language, not only the caption."))
    if first_3s.get("first_frame_high_energy") is not True:
        issues.append(issue(video_id, "first_3s.first_frame_high_energy", "required", "Open directly on the high-energy visible event from frame one.", "core"))
    try:
        if float(first_3s.get("high_energy_visible_by_seconds", 99)) > 0.5:
            issues.append(issue(video_id, "first_3s.high_energy_visible_by_seconds", "later_than_0.5s", "Move the visible high-energy event to frame one.", "core"))
        if float(first_3s.get("pre_hook_setup_seconds", 99)) != 0.0:
            issues.append(issue(video_id, "first_3s.pre_hook_setup_seconds", "must_be_zero", "Remove all setup before the high-energy opening beat.", "core"))
    except (TypeError, ValueError):
        issues.append(issue(video_id, "first_3s", "opening_timing_invalid", "Use numeric high_energy_visible_by_seconds and pre_hook_setup_seconds.", "core"))

    retention = video.get("retention", {})
    if not isinstance(retention, dict):
        retention = {}
    beats = retention.get("retention_beats", [])
    required_beats = MIN_RETENTION_BEATS.get(video_id, 3)
    if not isinstance(beats, list) or len(beats) < required_beats:
        issues.append(issue(video_id, "retention.retention_beats", "insufficient_beats", f"Add retention beats until this video has at least {required_beats}."))
    if "slow_opening" in retention.get("drop_risk_flags", []):
        issues.append(issue(video_id, "retention.drop_risk_flags", "slow_opening", "Replace slow opening with a conflict-first shot."))

    source_transform = video.get("source_transform", {})
    if not isinstance(source_transform, dict):
        source_transform = {}
    if score_value(source_transform, "source_transform_score_target") < MIN_SOURCE_TRANSFORM:
        issues.append(issue(video_id, "source_transform.source_transform_score_target", "below_75", "Patch story restructure or scene selection reason, not visual packaging only."))
    # Plot restructuring is optional. It may not be required merely to create
    # a different segment signature when chronological editing is clearer.
    if source_transform.get("limited_originality_risk") == "high":
        issues.append(issue(video_id, "source_transform.limited_originality_risk", "high", "Increase story transformation before render_job generation."))

    conversion = video.get("conversion", {})
    if not isinstance(conversion, dict):
        conversion = {}
    if conversion.get("watchbait_risk") != "low":
        issues.append(issue(video_id, "conversion.watchbait_risk", "not_low", "Make the claim match a visible story event and remove empty curiosity bait."))
    if not conversion.get("free_value_delivered"):
        issues.append(issue(video_id, "conversion.free_value_delivered", "missing", "State what value the free preview gives before asking for continuation."))
    if not conversion.get("paid_continuation_reason"):
        issues.append(issue(video_id, "conversion.paid_continuation_reason", "missing", "State the unresolved consequence or answer reserved for continuation."))

    return issues


def validate_plan(
    path: Path,
    selected_video_ids: list[str] | None = None,
    requested_account_ids: list[str] | None = None,
) -> dict[str, Any]:
    plan = load_json(path)
    videos = plan.get("videos", [])
    issues: list[dict[str, str]] = []
    selected = [item for item in (selected_video_ids or VIDEO_IDS) if is_formal_video_id(item)]
    if not selected:
        selected = VIDEO_IDS
    viral_outline = str(plan.get("viral_outline") or "").strip()
    if not complete_viral_outline(viral_outline):
        issues.append(issue("plan", "viral_outline", "missing_incomplete_or_over_50_words", "Codex must write one complete, drama-specific viral hook sentence of 8-50 English words; never truncate about.txt.", "core"))
    # Formal readiness is certified by deterministic gates, never by a model
    # self-declaration. This function validates plan content only.
    planning_method = str(plan.get("planning_method") or "")
    if not (
        planning_method == "codex_story_reasoning"
        or planning_method.startswith("codex_story_reasoning_")
        or planning_method == "model_independent_editorial_reasoning"
    ):
        issues.append(issue("plan", "planning_method", "not_approved_editorial_reasoning", "Regenerate from the staged story index, subtitle evidence, characters, and relationships with any approved planner model.", "core"))
    provenance = plan.get("model_provenance", {})
    if not isinstance(provenance, dict) or not provenance.get("model") or not provenance.get("generation_mode"):
        issues.append(issue("plan", "model_provenance", "missing", "Record the actual model and generation mode; static created_by labels are insufficient.", "core"))
    if MODEL_CANDIDATE_REQUIRED:
        drama = str(plan.get("drama_folder_name") or path.parent.name).strip()
        candidate_path = MODEL_CANDIDATE_ROOT / drama / MODEL_CANDIDATE_FILE
        coverage_path = MODEL_CANDIDATE_ROOT / drama / MODEL_COVERAGE_FILE
        recorded_candidate_path = ""
        recorded_candidate_sha = ""
        if isinstance(provenance, dict):
            recorded_candidate_path = str(provenance.get("local_model_candidate_path") or "").replace("\\", "/")
            recorded_candidate_sha = str(provenance.get("local_model_candidate_sha256") or "").strip().lower()
        if not candidate_path.exists():
            issues.append(issue("plan", "model_provenance.model_candidate_path", "missing_model_candidate_file", f"Run the staged model pipeline for {drama} before writing a formal Codex plan.", "core"))
        else:
            expected_path = str(candidate_path).replace("\\", "/")
            actual_sha = file_sha256(candidate_path)
            if recorded_candidate_path != expected_path:
                issues.append(issue("plan", "model_provenance.model_candidate_path", "missing_or_mismatched", "Formal plans must record the exact candidate file path used for review.", "core"))
            if recorded_candidate_sha != actual_sha:
                issues.append(issue("plan", "model_provenance.model_candidate_sha256", "missing_or_mismatched", "Formal plans must record the SHA256 of the candidate file used for review.", "core"))
            try:
                candidate_payload = load_json(candidate_path)
                manifest_path = MODEL_CANDIDATE_ROOT / drama / "drama_source_manifest.json"
                evidence_path = MODEL_CANDIDATE_ROOT / drama / "subtitle_evidence.jsonl"
                if evidence_path.exists():
                    evidence_sha = file_sha256(evidence_path)
                    if str(candidate_payload.get("selection_input_sha256") or "") not in {"", evidence_sha}:
                        issues.append(issue("plan", "candidate.selection_input_sha256", "missing_or_stale", "Regenerate local candidates from the current subtitle evidence.", "core"))
                    if str(provenance.get("selection_input_sha256") or "") not in {"", evidence_sha}:
                        issues.append(issue("plan", "model_provenance.selection_input_sha256", "missing_or_stale", "Recompile the plan from current local subtitle evidence.", "core"))
                if manifest_path.exists():
                    manifest = load_json(manifest_path)
                    expected_fingerprint = str(manifest.get("source_fingerprint") or "")
                    if str(candidate_payload.get("source_fingerprint") or "") != expected_fingerprint:
                        issues.append(issue("plan", "candidate.source_fingerprint", "missing_or_stale", "Regenerate the candidate from the current source fingerprint.", "core"))
            except Exception as exc:
                issues.append(issue("plan", "candidate_provenance_chain", "unreadable", f"Repair local candidate provenance chain: {exc}", "core"))
        # Legacy candidate_coverage_validation.json was written for full playlist5 runs.
        # For selected-video production, strict validation below is scoped to the
        # requested video ids and is the authoritative gate.
        if selected:
            if not coverage_path.exists():
                issues.append(issue("plan", "local_model_candidate_coverage_validation", "missing", "Local-model candidate coverage validation must exist and pass before formal planning.", "core"))
            else:
                try:
                    coverage = load_json(coverage_path)
                    if coverage.get("status") != "passed":
                        issues.append(issue("plan", "local_model_candidate_coverage_validation.status", "not_passed", "Repair local-model candidate coverage before formal planning.", "core"))
                except Exception as exc:
                    issues.append(issue("plan", "local_model_candidate_coverage_validation", "unreadable", f"Repair unreadable local-model coverage validation: {exc}", "core"))
        if candidate_path.exists():
            strict_coverage = validate_local_candidate_file(
                candidate_path,
                requested_account_ids or requested_accounts_for_plan(plan),
                selected,
            )
            if strict_coverage.get("status") != "passed":
                strict_issues = strict_coverage.get("issues", [])
                sample = "; ".join(str(item) for item in strict_issues[:8])
                issues.append(issue(
                    "plan",
                    "local_model_candidate_strict_validation",
                    "not_passed",
                    "Regenerate or patch local-model candidates so every requested account/video has structured first_3s hook data, hook_typography, safe text, and non-generic ending text. Issues: " + sample,
                    "core",
                ))
    if not isinstance(plan.get("main_characters"), (dict, list)) or not plan.get("main_characters"):
        issues.append(issue("plan", "main_characters", "missing", "Extract named characters, roles, motivations, and identity facts from subtitles and about.txt.", "core"))
    if not isinstance(plan.get("character_relationships"), (dict, list)) or not plan.get("character_relationships"):
        issues.append(issue("plan", "character_relationships", "missing", "Create an evidence-backed relationship map before selecting clips.", "core"))
    if not isinstance(plan.get("story_chain"), (dict, list)) or not plan.get("story_chain"):
        issues.append(issue("plan", "story_chain", "missing", "Build the chronological conflict, escalation, reveal, reversal, and unresolved consequence chain.", "core"))
    issues.extend(cut_safety_issues(plan, selected))
    candidates = plan.get("candidate_high_energy_segments", [])
    if not isinstance(candidates, list) or len(candidates) < 5:
        issues.append(issue("plan", "candidate_high_energy_segments", "fewer_than_5", "Build a subtitle-evidenced high-energy candidate pool before compiling the requested dynamic video scope.", "core"))
    elif any(not item.get("episode_id") or item.get("local_start_seconds") is None or not item.get("reason") for item in candidates if isinstance(item, dict)):
        issues.append(issue("plan", "candidate_high_energy_segments", "missing_evidence_fields", "Every candidate needs episode, local timecode, dialogue/context evidence, and selection reason.", "core"))
    if not isinstance(videos, list):
        videos = []
        issues.append(issue("plan", "videos", "missing_videos_array", "Create a videos array containing exactly the requested dynamic short and optional 04/05 scope.", "core"))

    seen = [str(video.get("video_id", "")) for video in videos if isinstance(video, dict)]
    for expected in selected:
        if expected not in seen:
            issues.append(issue(expected, "videos", "missing_video", "Patch in only this missing video block.", "core"))

    for video in videos:
        if isinstance(video, dict) and str(video.get("video_id", "")) in selected:
            issues.extend(validate_video(video))

    requested_accounts_list = requested_account_ids or requested_accounts_for_plan(plan)
    topology = validate_plan_topology(plan, requested_accounts_list, selected)
    for message in topology.get("issues", []):
        issues.append(issue("plan", "editorial_plan_topology", str(message), "Use exactly one top-level base block per video_id and put account_02-account_08 in approved_account_variants.", "core"))
    if len(requested_accounts_list) > 1:
        for video in videos:
            if not isinstance(video, dict):
                continue
            if str(video.get("video_id", "")) not in selected:
                continue
            variants = video.get("approved_account_variants", [])
            if not isinstance(variants, list) or not variants:
                issues.append(issue(str(video.get("video_id", "unknown")), "approved_account_variants", "missing", "Codex must provide quality-approved account variants or explicitly approve controlled reuse.", "core"))
                continue
            requested_non_base = set(requested_accounts_list) - {"account_01"}
            matched_requested_accounts: set[str] = set()
            for variant_index, variant in enumerate(variants, start=1):
                intended = variant.get("intended_account_ids") if isinstance(variant, dict) else []
                if isinstance(intended, str):
                    intended = [part.strip() for part in intended.split(",") if part.strip()]
                intended = [str(value) for value in (intended or [])]
                if not (set(intended) & requested_non_base):
                    continue
                matched_requested_accounts.update(set(intended) & requested_non_base)
                if not isinstance(variant, dict) or variant.get("quality_approved") is not True:
                    issues.append(issue(str(video.get("video_id", "unknown")), f"approved_account_variants[{variant_index}]", "not_quality_approved", "Codex must explicitly approve the variant after story and hook review.", "core"))
                    continue
                if score_value(variant, "first_3s_hook_score") < MIN_HOOK_SCORE:
                    issues.append(issue(str(video.get("video_id", "unknown")), f"approved_account_variants[{variant_index}].first_3s_hook_score", "below_80", "Do not trade hook quality for account difference.", "core"))
                variant_segments = variant.get("segments", [])
                if not isinstance(variant_segments, list) or not variant_segments:
                    issues.append(issue(str(video.get("video_id", "unknown")), f"approved_account_variants[{variant_index}].segments", "missing", "Select only subtitle-evidenced high-quality segments.", "core"))
                if str(video.get("video_id", "")) == "05_narrated_highlight":
                    variant_narration = variant.get("narration") or {}
                    variant_narration_segments = variant_narration.get("segments", []) if isinstance(variant_narration, dict) else []
                    if not variant_narration_segments:
                        issues.append(issue(str(video.get("video_id", "unknown")), f"approved_account_variants[{variant_index}].narration.segments", "required_variant_voiceover_missing", "Write narration that matches this account variant's exact visible clips.", "core"))
            for missing_account in sorted(requested_non_base - matched_requested_accounts):
                issues.append(issue(str(video.get("video_id", "unknown")), "approved_account_variants", f"missing_requested_account_{missing_account}", "Provide a quality-approved editorial variant for the requested account only.", "core"))

    continuity = validate_editorial_continuity(plan, requested_accounts_list, selected)
    for message in continuity.get("issues", []):
        parts = str(message).split(":", 2)
        video_id = parts[1] if len(parts) > 1 else "plan"
        issues.append(issue(video_id, "editorial_continuity_and_monetization", str(message), "Repair the failed emotion role, nonlinear structure, bridge, Cliffhanger, duration, segment boundary, or same-account overlap.", "core"))

    failed_video_ids = sorted({item["video_id"] for item in issues if item["video_id"] != "plan"})
    core_failed_video_ids = sorted({item["video_id"] for item in issues if item.get("severity") == "core"})
    plan_core_failure = any(item["video_id"] == "plan" and item.get("severity") == "core" for item in issues)
    full_regeneration_recommended = plan_core_failure or len(core_failed_video_ids) > max(1, len(selected)) * 0.4
    return {
        "status": "passed" if not issues else "failed",
        "checked_path": str(path).replace("\\", "/"),
        "selected_video_ids": selected,
        "requested_account_ids": requested_accounts_list,
        "editorial_continuity": continuity,
        "token_saving_mode": "patch_failed_fields_only",
        "full_regeneration_recommended": full_regeneration_recommended,
        "failed_video_count": len(failed_video_ids),
        "core_failed_video_count": len(core_failed_video_ids),
        "issue_count": len(issues),
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Local preflight QC for Codex reel plans.")
    parser.add_argument("--plan", required=True)
    parser.add_argument("--video-ids", default="", help="Comma-separated short_NNN ids and/or optional 04/05 ids.")
    parser.add_argument("--accounts", default="", help="Comma-separated requested account ids. Omit to use the plan account scope.")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    selected_video_ids = [item.strip() for item in (args.video_ids or "").split(",") if item.strip()] or None
    requested_accounts = [item.strip() for item in args.accounts.split(",") if item.strip()] or None
    result = validate_plan(Path(args.plan), selected_video_ids, requested_accounts)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())




