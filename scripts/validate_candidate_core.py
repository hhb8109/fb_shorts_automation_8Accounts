#!/usr/bin/env python3
from __future__ import annotations

import argparse
from difflib import SequenceMatcher
import json
import re
import textwrap
from pathlib import Path
from typing import Any

from production_contract import (
    generate_short_video_ids,
    industry_hashtag_tail,
    is_short_video_id,
    same_account_body_overlap_seconds_max,
    segment_count_range,
    short_cta_duration_range,
    short_emotion_unit,
    short_raw_clip_seconds_max,
)

VIDEO_IDS = generate_short_video_ids(3)
ACCOUNTS = [f"account_{index:02d}" for index in range(1, 9)]


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))




ROOT = Path("D:/fb_shorts_automation_8Accounts")


def account_angle_map() -> dict[str, str]:
    try:
        data = load_json(ROOT / "configs" / "eight_account_experiment_rules.json")
    except Exception:
        return {}
    angles = data.get("account_angles", {}) if isinstance(data, dict) else {}
    return {str(key): str(value) for key, value in angles.items() if str(value).strip()}


def candidate_account_angle(item: dict[str, Any]) -> str:
    for key in ("account_angle", "angle", "story_angle", "viewing_angle"):
        value = str(item.get(key, "") or "").strip()
        if value:
            return value
    return ""


def pair_set(items: Any) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    if not isinstance(items, list):
        return pairs
    for item in items:
        if not isinstance(item, dict):
            continue
        account_id = str(item.get("account_id", "")).strip()
        video_id = str(item.get("video_id", "")).strip()
        if account_id and video_id:
            pairs.add((account_id, video_id))
    return pairs


def safe_text_line_count(text: str, width: int) -> int:
    clean = " ".join(str(text or "").replace("\n", " ").split())
    return len(textwrap.wrap(clean, width=width, break_long_words=False, break_on_hyphens=False))


def is_all_caps_text(text: str) -> bool:
    letters = [char for char in str(text or "") if char.isalpha()]
    return bool(letters) and all(char.upper() == char for char in letters)


def contains_emoji(text: str) -> bool:
    return any(ord(char) > 0xFFFF or 0x2600 <= ord(char) <= 0x27BF for char in str(text or ""))


def emoji_count(text: str) -> int:
    return sum(1 for char in str(text or "") if ord(char) > 0xFFFF or 0x2600 <= ord(char) <= 0x27BF)


DIRECTIONAL_CTA_EMOJI_PATTERN = re.compile(r"[🚨👇🔗👉✨🍿]")
GOSSIP_STYLE_SIGNAL_PATTERN = re.compile(
    r"(?i)\b("
    r"toxic|trash|audacity|screaming|screamed|jaw|messy|betray(?:al|ed)?|"
    r"humiliat(?:e|ed|ion)|slap|karma|revenge|receipts?|exposed?|worthless|"
    r"froze|collapse[sd]?|blood|bleeding|mistress|destroy(?:ed|ing)?|"
    r"dismantl(?:e|ed|ing)|downfall|power move|pure cinema|legendary|"
    r"unreal|crushed|crumble[sd]?|fraud|fake|secret|CEO|empire"
    r")\b|[!?]"
)


def gossip_style_signal_count(text: str) -> int:
    return len(GOSSIP_STYLE_SIGNAL_PATTERN.findall(str(text or "")))


def normalized_color_values(value: Any) -> set[str]:
    if isinstance(value, list):
        return {str(item).strip().upper() for item in value}
    return {part.strip().upper() for part in re.split(r"\bor\b|,|/", str(value or ""), flags=re.I) if part.strip()}


def time_range_from_hook(value: Any) -> tuple[str, float, float] | None:
    """Return source/episode plus local start/end for the dynamic opening beat."""
    if not isinstance(value, dict):
        return None
    source = str(value.get("source_file") or value.get("episode_id") or "").strip()
    if not source:
        return None
    try:
        start = float(value.get("local_start_seconds"))
        end = float(value.get("local_end_seconds"))
    except (TypeError, ValueError):
        return None
    if end <= start:
        return None
    return source, start, end


def ranges_overlap(left: tuple[str, float, float], right: tuple[str, float, float]) -> bool:
    return left[0] == right[0] and min(left[2], right[2]) > max(left[1], right[1])


def candidate_body_intervals(item: dict[str, Any]) -> list[tuple[str, float, float]]:
    unit = item.get("reel_monetization_unit")
    preview_id = str(unit.get("flashforward_hook_segment_id") or "").strip() if isinstance(unit, dict) else ""
    intervals: list[tuple[str, float, float]] = []
    for segment in item.get("segments", []) or []:
        if not isinstance(segment, dict) or str(segment.get("segment_id") or "").strip() == preview_id:
            continue
        source = str(segment.get("source_file") or segment.get("episode_id") or "").strip().lower().replace("\\", "/")
        try:
            start = float(segment.get("local_start_seconds"))
            end = float(segment.get("local_end_seconds"))
        except (TypeError, ValueError):
            continue
        if source and end > start:
            intervals.append((source, start, end))
    return intervals


def candidate_story_unit_keys(item: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for segment in item.get("segments", []) or []:
        if not isinstance(segment, dict):
            continue
        key = str(
            segment.get("story_source_unit_id")
            or segment.get("source_file")
            or segment.get("episode_id")
            or ""
        ).strip()
        if key:
            keys.add(key)
    return keys


def interval_overlap_seconds(left: list[tuple[str, float, float]], right: list[tuple[str, float, float]]) -> float:
    return sum(
        max(0.0, min(end_a, end_b) - max(start_a, start_b))
        for source_a, start_a, end_a in left
        for source_b, start_b, end_b in right
        if source_a == source_b
    )


def controlled_reuse_is_declared(item: dict[str, Any]) -> bool:
    reuse = item.get("controlled_reuse")
    if not isinstance(reuse, dict) or reuse.get("enabled") is not True:
        return False
    return all(
        str(reuse.get(field, "") or "").strip()
        for field in ("reason", "base_account_or_video", "differences")
    )


def normalized_cta_signature(item: dict[str, Any]) -> str:
    ending_cta = item.get("ending_cta")
    if not isinstance(ending_cta, dict):
        return ""
    value = " ".join(
        str(ending_cta.get(field, "") or "")
        for field in ("line_1_text", "line_2_text")
    ).lower()
    return " ".join(re.findall(r"[a-z0-9']+", value))


def validate_candidate_quality(data: dict[str, Any], expected: set[tuple[str, str]]) -> list[str]:
    issues: list[str] = []
    video_candidates = data.get("video_plan_candidates", [])
    if not isinstance(video_candidates, list):
        return ["video_plan_candidates:not_array"]

    required_first_3s_fields = [
        "hook_text",
        "visible_event",
        "first_frame_description",
        "first_frame_high_energy",
        "high_energy_visible_by_seconds",
        "pre_hook_setup_seconds",
        "episode_id",
        "local_start_seconds",
        "local_end_seconds",
        "first_3s_hook_score",
        "visual_shock_score",
        "emotional_resonance_score",
        "camera_language",
        "why_viewer_needs_next_second",
    ]
    forbidden_cta_fragments = [
        "find out",
        "watch now",
        "full story",
        "the room went silent",
        "patent",
        "deal ends",
        "she left",
        "he lied",
        "no mercy",
    ]
    url_re = re.compile(r"https?://|www\.", re.I)
    generic_hashtags = {"#drama", "#dramareels", "#fyp", "#viral", "#shorts"}
    raw_marker_re = re.compile(
        r"(?i)\b(?:account_\d{2}\s+(?:reaction|pinned_comment|description)|"
        r"pinned_comment|facebook_description|description|hashtags)\s*:"
    )
    academic_summary_phrases = (
        "this preview follows",
        "status reversal",
        "character development",
        "revenge arc",
        "selected cut",
        "evidence and status reversal",
        "insult, evidence, and status reversal",
        "narrative arc",
        "plot progression",
    )
    generic_redirect_phrases = (
        "the twist everyone is waiting for",
        "changes everything",
        "the full story",
        "you won't believe",
        "watch now",
        "find out",
    )
    fixed_pinned_redirect_re = re.compile(
        r"(?i)\blink\s+in\s+the\s+pinned\s+comment\s+below\s*[👇\.\!\?]*"
    )
    required_industry_tail = [tag.lower() for tag in industry_hashtag_tail()]
    hook_ranges_by_video: dict[str, dict[str, tuple[str, float, float]]] = {}
    cta_signatures: dict[str, tuple[str, str]] = {}

    for item in video_candidates:
        if not isinstance(item, dict):
            issues.append("video_plan_candidate:not_object")
            continue
        account_id = str(item.get("account_id", "")).strip()
        video_id = str(item.get("video_id", "")).strip()
        if (account_id, video_id) not in expected:
            continue
        prefix = f"{account_id}:{video_id}"
        candidate_segments = item.get("segments")
        minimum_segments, maximum_segments = segment_count_range(video_id)
        if not isinstance(candidate_segments, list) or not minimum_segments <= len(candidate_segments) <= maximum_segments:
            actual_count = len(candidate_segments) if isinstance(candidate_segments, list) else 0
            issues.append(f"{prefix}:segment_count_{actual_count}_expected_{minimum_segments}-{maximum_segments}")
        if isinstance(candidate_segments, list) and is_short_video_id(video_id):
            for segment_index, segment in enumerate(candidate_segments, start=1):
                if not isinstance(segment, dict):
                    continue
                try:
                    raw_seconds = float(segment.get("local_end_seconds")) - float(segment.get("local_start_seconds"))
                    if raw_seconds > short_raw_clip_seconds_max() + 0.05:
                        issues.append(f"{prefix}:segment_{segment_index}_raw_clip_exceeds_15s")
                except (TypeError, ValueError, KeyError):
                    issues.append(f"{prefix}:segment_{segment_index}_timecode_invalid")
        expected_angle = account_angle_map().get(account_id, "")
        declared_angle = candidate_account_angle(item)
        angle_evidence = item.get("account_angle_evidence")
        if not expected_angle:
            issues.append(f"{prefix}:account_angle_config_missing")
        elif not declared_angle:
            issues.append(f"{prefix}:account_angle_missing_expected_{expected_angle}")
        elif declared_angle != expected_angle:
            issues.append(f"{prefix}:account_angle_mismatch_expected_{expected_angle}_got_{declared_angle}")
        if not isinstance(angle_evidence, dict):
            issues.append(f"{prefix}:account_angle_evidence_missing")
        else:
            required_ev = ("required_angle", "subtitle_or_visual_evidence", "why_this_segment_matches_account_angle")
            for field in required_ev:
                if not str(angle_evidence.get(field, "") or "").strip():
                    issues.append(f"{prefix}:account_angle_evidence_{field}_missing")
            if expected_angle and str(angle_evidence.get("required_angle", "")).strip() not in {"", expected_angle}:
                issues.append(f"{prefix}:account_angle_evidence_required_angle_mismatch")

        exclusive_hook = item.get("00_3to10s_exclusive_hook_timecode")
        hook_range = time_range_from_hook(exclusive_hook)
        if exclusive_hook not in (None, {}, "") and hook_range is None:
            issues.append(f"{prefix}:exclusive_3to10s_hook_timecode_invalid")
        elif hook_range is not None:
            hook_duration = hook_range[2] - hook_range[1]
            if hook_duration < 3.0:
                issues.append(f"{prefix}:opening_beat_duration_below_3s")
            if isinstance(exclusive_hook, dict):
                if not str(exclusive_hook.get("hook_category", "") or "").strip():
                    issues.append(f"{prefix}:exclusive_hook_category_missing")
                if not str(exclusive_hook.get("subtitle_or_visual_evidence", "") or "").strip():
                    issues.append(f"{prefix}:exclusive_hook_evidence_missing")
                if not str(exclusive_hook.get("mutual_exclusion_note", "") or "").strip():
                    issues.append(f"{prefix}:exclusive_hook_mutual_exclusion_note_missing")
            seen_for_video = hook_ranges_by_video.setdefault(video_id, {})
            for other_account, other_range in seen_for_video.items():
                if ranges_overlap(hook_range, other_range):
                    if not controlled_reuse_is_declared(item):
                        issues.append(f"{prefix}:hook_overlap_without_declared_controlled_reuse_{other_account}")
            seen_for_video[account_id] = hook_range

        retention = item.get("opening_retention_unit")
        if not isinstance(retention, dict):
            issues.append(f"{prefix}:opening_retention_unit_missing")
        else:
            required_retention_fields = (
                "hook_segment",
                "first_frame_high_energy",
                "first_frame_evidence",
                "first_frame_conflict_type",
                "first_frame_visual_evidence",
                "first_frame_visually_legible",
                "neutral_or_setup_frame",
                "opening_motion_blur",
                "dialogue_only_without_visible_trigger",
                "high_energy_visible_by_seconds",
                "pre_hook_setup_seconds",
                "physical_action_hook",
                "hook_action_type",
                "hook_promise",
                "hook_complete_dialogue_or_action",
                "context_bridge_segments",
                "bridge_explains_hook",
                "main_conflict",
                "hook_payoff_segment_id",
                "payoff_type",
                "unexplained_time_jump",
                "unexplained_character_switch",
            )
            for field in required_retention_fields:
                if field not in retention:
                    issues.append(f"{prefix}:opening_retention_unit_{field}_missing")
            if retention.get("hook_complete_dialogue_or_action") is not True:
                issues.append(f"{prefix}:hook_dialogue_or_action_incomplete")
            if retention.get("first_frame_high_energy") is not True:
                issues.append(f"{prefix}:first_frame_not_high_energy")
            if not str(retention.get("first_frame_evidence", "") or "").strip():
                issues.append(f"{prefix}:first_frame_evidence_missing")
            if str(retention.get("first_frame_conflict_type") or "").strip() not in {
                "physical_confrontation",
                "public_humiliation",
                "visible_threat",
                "evidence_reveal",
                "rescue_or_interruption",
                "status_reversal",
                "acute_emotional_collapse",
                "antagonist_attack",
                "high_stakes_reaction_with_visible_trigger",
            }:
                issues.append(f"{prefix}:first_frame_conflict_type_not_strong")
            if not str(retention.get("first_frame_visual_evidence") or "").strip():
                issues.append(f"{prefix}:first_frame_visual_evidence_missing")
            if retention.get("first_frame_visually_legible") is not True:
                issues.append(f"{prefix}:first_frame_not_visually_legible")
            if retention.get("neutral_or_setup_frame") is not False:
                issues.append(f"{prefix}:neutral_or_setup_frame_forbidden")
            if retention.get("opening_motion_blur") is not False:
                issues.append(f"{prefix}:opening_motion_blur_forbidden")
            if retention.get("dialogue_only_without_visible_trigger") is not False:
                issues.append(f"{prefix}:dialogue_only_without_visible_trigger_forbidden")
            opening_verification = item.get("opening_visual_verification")
            if not isinstance(opening_verification, dict):
                issues.append(f"{prefix}:opening_visual_verification_missing")
            else:
                if opening_verification.get("status") != "passed":
                    issues.append(f"{prefix}:opening_visual_verification_failed")
                try:
                    if float(opening_verification.get("confidence", 0.0) or 0.0) < 0.85:
                        issues.append(f"{prefix}:opening_visual_confidence_below_0.85")
                except (TypeError, ValueError):
                    issues.append(f"{prefix}:opening_visual_confidence_invalid")
                if opening_verification.get("first_frame_conflict_visible") is not True:
                    issues.append(f"{prefix}:opening_visual_conflict_not_visible_in_first_frame")
                if opening_verification.get("first_frame_legible") is not True:
                    issues.append(f"{prefix}:opening_visual_first_frame_not_legible")
                if opening_verification.get("neutral_or_setup_frame") is not False:
                    issues.append(f"{prefix}:opening_visual_neutral_or_setup_frame_forbidden")
                if opening_verification.get("motion_blur") is not False:
                    issues.append(f"{prefix}:opening_visual_motion_blur_forbidden")
                if str(opening_verification.get("visual_evidence_source") or "") not in {
                    "local_multiframe_verification",
                    "local_multiframe_review",
                }:
                    issues.append(f"{prefix}:opening_visual_evidence_source_invalid")
                hook_segment = retention.get("hook_segment")
                if isinstance(hook_segment, dict):
                    expected_source = str(hook_segment.get("source_file") or "").strip().lower().replace("\\", "/")
                    actual_source = str(opening_verification.get("source_file") or "").strip().lower().replace("\\", "/")
                    if expected_source and actual_source != expected_source:
                        issues.append(f"{prefix}:opening_visual_source_mismatch")
                    expected_episode = str(hook_segment.get("episode_id") or "").strip()
                    actual_episode = str(opening_verification.get("episode_id") or "").strip()
                    if expected_episode and actual_episode != expected_episode:
                        issues.append(f"{prefix}:opening_visual_episode_mismatch")
                frames = opening_verification.get("evidence_frames")
                if not isinstance(frames, list) or len(frames) < 3:
                    issues.append(f"{prefix}:opening_visual_evidence_frames_below_3")
                else:
                    roles = {
                        str(frame.get("role") or "").strip()
                        for frame in frames if isinstance(frame, dict)
                    }
                    if not {
                        "first_frame",
                        "trigger_or_conflict",
                        "reaction_or_consequence",
                    }.issubset(roles):
                        issues.append(f"{prefix}:opening_visual_frame_roles_incomplete")
            try:
                if float(retention.get("high_energy_visible_by_seconds", 99)) > 0.5:
                    issues.append(f"{prefix}:high_energy_not_visible_by_0.5s")
                if float(retention.get("pre_hook_setup_seconds", 99)) != 0.0:
                    issues.append(f"{prefix}:pre_hook_setup_must_be_zero")
            except (TypeError, ValueError):
                issues.append(f"{prefix}:opening_start_timing_invalid")
            if retention.get("physical_action_hook") is True:
                verification = item.get("visual_verification")
                if not isinstance(verification, dict):
                    verification = retention.get("visual_verification")
                if not isinstance(verification, dict):
                    issues.append(f"{prefix}:physical_action_visual_verification_missing")
                else:
                    if verification.get("status") != "passed":
                        issues.append(f"{prefix}:physical_action_visual_verification_failed")
                    try:
                        visual_confidence = float(verification.get("confidence", 0.0) or 0.0)
                    except (TypeError, ValueError):
                        visual_confidence = 0.0
                    if visual_confidence < 0.85:
                        issues.append(f"{prefix}:physical_action_visual_confidence_below_0.85")
                    evidence_frames = verification.get("evidence_frames")
                    if not isinstance(evidence_frames, list) or len(evidence_frames) < 3:
                        issues.append(f"{prefix}:physical_action_visual_evidence_frames_below_3")
                    phases = verification.get("detected_phases")
                    if not isinstance(phases, list) or len(phases) < 2:
                        issues.append(f"{prefix}:physical_action_detected_phases_below_2")
                    if verification.get("action_complete") is not True:
                        issues.append(f"{prefix}:physical_action_incomplete")
                    if verification.get("metaphorical_face_slap") is True:
                        issues.append(f"{prefix}:metaphorical_face_slap_cannot_pass_as_literal_action")
                    if str(verification.get("visual_evidence_source", "")) not in {
                        "local_multiframe_verification",
                        "local_multiframe_review",
                    }:
                        issues.append(f"{prefix}:physical_action_visual_evidence_source_invalid")
            if not isinstance(retention.get("context_bridge_segments"), list) or not retention.get("context_bridge_segments"):
                issues.append(f"{prefix}:context_bridge_missing")
            if retention.get("bridge_explains_hook") is not True:
                issues.append(f"{prefix}:bridge_does_not_explain_hook")
            if retention.get("unexplained_time_jump") is not False:
                issues.append(f"{prefix}:unexplained_time_jump")
            if retention.get("unexplained_character_switch") is not False:
                issues.append(f"{prefix}:unexplained_character_switch")

        if is_short_video_id(video_id):
            monetization = item.get("reel_monetization_unit")
            if not isinstance(monetization, dict):
                issues.append(f"{prefix}:reel_monetization_unit_missing")
            else:
                expected_emotion = short_emotion_unit(video_id)
                if str(monetization.get("emotion_unit") or "").strip() != expected_emotion:
                    issues.append(f"{prefix}:emotion_unit_expected_{expected_emotion}")
                if str(monetization.get("structure") or "").strip() != "flashforward_cause_return_cliffhanger":
                    issues.append(f"{prefix}:nonlinear_structure_invalid")
                for field in (
                    "flashforward_hook_segment_id",
                    "cause_flashback_segment_ids",
                    "return_to_hook_segment_id",
                    "cliffhanger_segment_id",
                    "cliffhanger_question",
                    "cliffhanger_evidence",
                    "cliffhanger_type",
                    "last_story_frame_evidence",
                    "story_end_seconds",
                    "cta_duration_seconds",
                ):
                    if monetization.get(field) in (None, "", []):
                        issues.append(f"{prefix}:reel_monetization_unit_{field}_missing")
                for field in ("cliffhanger_is_last_story_beat", "new_unresolved_crisis", "answer_withheld", "source_grounded"):
                    if monetization.get(field) is not True:
                        issues.append(f"{prefix}:{field}_must_be_true")
                try:
                    cta_seconds = float(monetization.get("cta_duration_seconds"))
                    cta_min, cta_max = short_cta_duration_range()
                    if not cta_min <= cta_seconds <= cta_max:
                        issues.append(f"{prefix}:cta_duration_outside_2_to_3_seconds")
                except (TypeError, ValueError, KeyError):
                    issues.append(f"{prefix}:cta_duration_invalid")
                if expected_emotion == "identity_reversal" and len(candidate_story_unit_keys(item)) < 2:
                    issues.append(f"{prefix}:identity_reversal_cross_episode_contrast_required")

        cover_text = str(item.get("cover_text", "")).strip()
        top_title = str(item.get("top_title", "")).strip()
        if not cover_text:
            issues.append(f"{prefix}:cover_text_missing")
        elif len(cover_text.replace("\n", " ")) > 40 or safe_text_line_count(cover_text, 20) > 2:
            issues.append(f"{prefix}:cover_text_screen_safe_failed")
        if not top_title:
            issues.append(f"{prefix}:top_title_missing")
        elif len(top_title.replace("\n", " ")) > 72 or safe_text_line_count(top_title, 24) > 3:
            issues.append(f"{prefix}:top_title_screen_safe_failed")
        for index, transition in enumerate(item.get("transition_texts", []) or []):
            text = str(transition).strip()
            if len(text.replace("\n", " ")) > 72 or safe_text_line_count(text, 24) > 3:
                issues.append(f"{prefix}:transition_text_{index}_screen_safe_failed")
        ending_cta = item.get("ending_cta")
        if not isinstance(ending_cta, dict):
            issues.append(f"{prefix}:ending_cta_missing")
        else:
            ending_text = " ".join(
                str(ending_cta.get(field, "") or "").strip()
                for field in ("line_1_text", "line_2_text")
            ).lower()
            if any(fragment in ending_text for fragment in forbidden_cta_fragments):
                issues.append(f"{prefix}:ending_cta_direct_guidance_or_generic")
            if "the room went silent" in ending_text:
                issues.append(f"{prefix}:ending_cta_fixed_suffix_forbidden")
            if ending_cta.get("claim_supported") is not True:
                issues.append(f"{prefix}:ending_cta_claim_not_supported")
            if ending_cta.get("template_reuse") is not False:
                issues.append(f"{prefix}:ending_cta_template_reuse_forbidden")
            if not str(ending_cta.get("evidence_segment_id") or "").strip():
                issues.append(f"{prefix}:ending_cta_evidence_segment_id_missing")
            if not str(ending_cta.get("evidence_quote") or "").strip():
                issues.append(f"{prefix}:ending_cta_evidence_quote_missing")
            monetization = item.get("reel_monetization_unit")
            if isinstance(monetization, dict):
                line_1 = " ".join(
                    re.findall(r"[a-z0-9']+", str(ending_cta.get("line_1_text") or "").lower())
                )
                question = " ".join(
                    re.findall(r"[a-z0-9']+", str(monetization.get("cliffhanger_question") or "").lower())
                )
                if line_1 != question:
                    issues.append(f"{prefix}:ending_cta_line_1_must_equal_cliffhanger_question")
            signature = normalized_cta_signature(item)
            if signature:
                if signature in cta_signatures:
                    other_account, other_video = cta_signatures[signature]
                    issues.append(
                        f"{prefix}:ending_cta_duplicate_template_of_{other_account}:{other_video}"
                    )
                else:
                    for other_signature, (other_account, other_video) in cta_signatures.items():
                        if SequenceMatcher(None, signature, other_signature).ratio() >= 0.82:
                            issues.append(
                                f"{prefix}:ending_cta_near_duplicate_template_of_"
                                f"{other_account}:{other_video}"
                            )
                            break
                    cta_signatures[signature] = (account_id, video_id)

        screen_hook = item.get("00_screen_hook")
        if not isinstance(screen_hook, dict):
            issues.append(f"{prefix}:00_screen_hook_missing")
        else:
            line_1 = str(screen_hook.get("line_1_text", "")).strip()
            line_2 = str(screen_hook.get("line_2_text", "")).strip()
            if not line_1:
                issues.append(f"{prefix}:00_screen_hook_line_1_missing")
            elif not is_all_caps_text(line_1):
                issues.append(f"{prefix}:00_screen_hook_line_1_not_all_caps")
            if not line_2:
                issues.append(f"{prefix}:00_screen_hook_line_2_missing")
            elif not is_all_caps_text(line_2):
                issues.append(f"{prefix}:00_screen_hook_line_2_not_all_caps")
            if screen_hook.get("claim_supported") is not True:
                issues.append(f"{prefix}:00_screen_hook_claim_not_supported")
            if not isinstance(screen_hook.get("evidence_segment_ids"), list) or not screen_hook.get("evidence_segment_ids"):
                issues.append(f"{prefix}:00_screen_hook_evidence_segment_ids_missing")
            fire_emoji_text = ""
            specs = screen_hook.get("capcut_visual_specifications")
            if isinstance(specs, dict):
                fire_emoji_text = str(specs.get("fire_emoji_text") or "").strip()
            if contains_emoji(line_1) or contains_emoji(line_2):
                issues.append(f"{prefix}:00_screen_hook_inline_emoji_forbidden")
            if not contains_emoji(fire_emoji_text):
                issues.append(f"{prefix}:00_screen_hook_fire_emoji_missing")
            specs = screen_hook.get("capcut_visual_specifications")
            if not isinstance(specs, dict):
                issues.append(f"{prefix}:00_screen_hook_capcut_visual_specifications_missing")
            else:
                font = str(specs.get("font_name", "")).strip()
                if font not in {"Montserrat-Black", "Impact", "Montserrat-Black or Impact"}:
                    issues.append(f"{prefix}:00_screen_hook_font_not_allowed")
                line_1_colors = normalized_color_values(specs.get("text_color_line_1"))
                if "#FFD700" not in line_1_colors:
                    issues.append(f"{prefix}:00_screen_hook_line_1_color_invalid")
                line_2_colors = normalized_color_values(specs.get("text_color_line_2"))
                if "#FFFFFF" not in line_2_colors:
                    issues.append(f"{prefix}:00_screen_hook_line_2_color_invalid")
                stroke = specs.get("stroke_outline")
                if not isinstance(stroke, dict):
                    issues.append(f"{prefix}:00_screen_hook_stroke_outline_missing")
                else:
                    if str(stroke.get("color", "")).strip().upper() != "#000000":
                        issues.append(f"{prefix}:00_screen_hook_stroke_color_invalid")
                    width_raw = str(stroke.get("width_pt", "")).strip()
                    width_numbers = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", width_raw)]
                    if not width_numbers or min(width_numbers) < 12 or max(width_numbers) > 15:
                        issues.append(f"{prefix}:00_screen_hook_stroke_width_invalid")
                position = str(specs.get("position", "")).strip().lower().replace(" ", "_")
                if position != "upper_third":
                    issues.append(f"{prefix}:00_screen_hook_position_invalid")
                try:
                    y1 = float(specs.get("line_1_transform_y"))
                    y2 = float(specs.get("line_2_transform_y"))
                    # User-calibrated Jianying positions after shifting the
                    # whole hook group down by 2402 UI Y units.
                    if abs(y1 - (-0.6710416667)) > 0.002 or abs(y2 - (-0.78125)) > 0.002:
                        issues.append(f"{prefix}:00_screen_hook_transform_y_out_of_safe_range")
                except (TypeError, ValueError):
                    issues.append(f"{prefix}:00_screen_hook_transform_y_missing_or_invalid")
                duration = specs.get("duration")
                if not isinstance(duration, dict):
                    issues.append(f"{prefix}:00_screen_hook_duration_missing")
                else:
                    if str(duration.get("start", "")).strip() != "00:00:00" or str(duration.get("end", "")).strip() != "00:00:03":
                        issues.append(f"{prefix}:00_screen_hook_duration_not_0_to_3")
                    if duration.get("must_disappear_at_second_3") is not True:
                        issues.append(f"{prefix}:00_screen_hook_missing_disappear_at_3s")
                target_tracks = {str(track).strip() for track in specs.get("target_tracks", []) or []}
                if target_tracks and not target_tracks.issubset({"ScreenHookLine1", "ScreenHookFire", "ScreenHookLine2"}):
                    issues.append(f"{prefix}:00_screen_hook_invalid_target_track")
                if str(specs.get("must_not_change_dialogue_subtitles_track", "")).strip() not in {"", "Subtitles"}:
                    issues.append(f"{prefix}:00_screen_hook_dialogue_subtitle_rule_invalid")

        first_3s = item.get("first_3s")
        if not isinstance(first_3s, dict):
            issues.append(f"{prefix}:first_3s_not_structured_object")
        else:
            for field in required_first_3s_fields:
                if first_3s.get(field) in (None, ""):
                    issues.append(f"{prefix}:first_3s_{field}_missing")
            try:
                if float(first_3s.get("first_3s_hook_score", 0)) < 80:
                    issues.append(f"{prefix}:first_3s_hook_score_below_80")
                if float(first_3s.get("visual_shock_score", 0)) < 18:
                    issues.append(f"{prefix}:visual_shock_score_below_18")
                if float(first_3s.get("emotional_resonance_score", 0)) < 15:
                    issues.append(f"{prefix}:emotional_resonance_score_below_15")
                if first_3s.get("first_frame_high_energy") is not True:
                    issues.append(f"{prefix}:first_frame_not_high_energy")
                if float(first_3s.get("high_energy_visible_by_seconds", 99)) > 0.5:
                    issues.append(f"{prefix}:high_energy_not_visible_by_0.5s")
                if float(first_3s.get("pre_hook_setup_seconds", 99)) != 0.0:
                    issues.append(f"{prefix}:pre_hook_setup_must_be_zero")
            except (TypeError, ValueError):
                issues.append(f"{prefix}:first_3s_scores_not_numeric")

        typography = item.get("hook_typography")
        if not isinstance(typography, dict):
            issues.append(f"{prefix}:hook_typography_missing")
        else:
            safe_area = typography.get("safe_area")
            if not isinstance(safe_area, dict):
                issues.append(f"{prefix}:hook_typography_safe_area_missing")
            try:
                max_font_size = float(typography.get("max_font_size", (safe_area or {}).get("max_font_size", 0)) or 0)
                if max_font_size > 10.5:
                    issues.append(f"{prefix}:hook_typography_max_font_size_too_large")
            except (TypeError, ValueError):
                issues.append(f"{prefix}:hook_typography_max_font_size_not_numeric")

    for account_id in sorted({str(item.get("account_id") or "") for item in video_candidates if isinstance(item, dict)}):
        account_items = [
            item for item in video_candidates
            if isinstance(item, dict)
            and str(item.get("account_id") or "") == account_id
            and is_short_video_id(str(item.get("video_id") or ""))
        ]
        overlap_limit = same_account_body_overlap_seconds_max()
        for left_index, left_item in enumerate(account_items):
            for right_item in account_items[left_index + 1:]:
                overlap = interval_overlap_seconds(candidate_body_intervals(left_item), candidate_body_intervals(right_item))
                if overlap > overlap_limit + 0.001:
                    issues.append(
                        f"{account_id}:{left_item.get('video_id')}:{right_item.get('video_id')}:"
                        f"same_account_body_overlap_{overlap:.3f}s_exceeds_{overlap_limit:g}s"
                    )

    candidate_copy_disabled = (
        data.get("candidate_copy_status") == "disabled_until_locked_final_edit_evidence"
        or str(data.get("pipeline_version", "")).startswith("2026-07-18-cliffhanger-gradient")
    )
    publish_candidates = data.get("publish_copy_candidates", [])
    if not isinstance(publish_candidates, list):
        issues.append("publish_copy_candidates:not_array")
        return issues
    if candidate_copy_disabled:
        return issues
    pinned_norm_seen: dict[str, str] = {}
    pinned_opening_seen: dict[str, str] = {}
    description_redirect_seen: dict[tuple[str, str], str] = {}
    hashtag_signature_seen: dict[tuple[str, str], str] = {}
    for item in publish_candidates:
        if not isinstance(item, dict):
            issues.append("publish_copy_candidate:not_object")
            continue
        account_id = str(item.get("account_id", "")).strip()
        video_id = str(item.get("video_id", "")).strip()
        if (account_id, video_id) not in expected:
            continue
        prefix = f"{account_id}:{video_id}"
        description = str(item.get("facebook_description", "")).strip()
        pinned = str(item.get("pinned_comment", "")).strip()
        if url_re.search(description):
            issues.append(f"{prefix}:facebook_description_contains_url")
        if "pinned comment" not in description.lower():
            issues.append(f"{prefix}:facebook_description_missing_pinned_comment_redirect")
        if fixed_pinned_redirect_re.search(description):
            issues.append(f"{prefix}:fixed_pinned_comment_redirect_template_forbidden")
        sentences = [part for part in re.split(r"(?<=[.!?])\s+", description) if part.strip()]
        if len(sentences) != 3:
            issues.append(f"{prefix}:facebook_description_not_3_sentences")
        if sentences:
            last_sentence = sentences[-1].lower()
            for phrase in generic_redirect_phrases:
                if phrase in last_sentence:
                    issues.append(f"{prefix}:generic_pinned_comment_redirect_forbidden:{phrase.replace(' ', '_')}")
        if description and gossip_style_signal_count(description) < 2:
            issues.append(f"{prefix}:publish_copy_gossip_style_too_weak")
        pinned_redirect_sentences = [sentence for sentence in sentences if "pinned comment" in sentence.lower()]
        if pinned_redirect_sentences:
            redirect_signature = re.sub(r"[^a-z0-9\s]", "", pinned_redirect_sentences[-1].lower())
            redirect_signature = re.sub(r"\s+", " ", redirect_signature).strip()
            if redirect_signature:
                key = (video_id, redirect_signature)
                if key in description_redirect_seen:
                    issues.append(f"{prefix}:duplicate_description_pinned_redirect_matches_{description_redirect_seen[key]}")
                else:
                    description_redirect_seen[key] = prefix
        if not pinned or not url_re.search(pinned):
            issues.append(f"{prefix}:pinned_comment_missing_affiliate_link")
        if pinned and emoji_count(pinned) < 4:
            issues.append(f"{prefix}:pinned_comment_missing_visual_emoji_layout")
        if pinned and not DIRECTIONAL_CTA_EMOJI_PATTERN.search(pinned):
            issues.append(f"{prefix}:pinned_comment_missing_directional_cta_emoji")
        viewer_text = "\n".join([description, pinned])
        if raw_marker_re.search(viewer_text):
            issues.append(f"{prefix}:raw_internal_marker_in_publish_copy")
        lowered_viewer_text = viewer_text.lower()
        for phrase in academic_summary_phrases:
            if phrase in lowered_viewer_text:
                issues.append(f"{prefix}:academic_summary_phrase_forbidden:{phrase.replace(' ', '_')}")
        if pinned:
            pinned_body = url_re.sub("", pinned).strip()
            pinned_norm = " ".join(pinned_body.lower().split())
            pinned_opening = pinned_norm[:120]
            if pinned_norm in pinned_norm_seen:
                issues.append(f"{prefix}:duplicate_pinned_comment_matches_{pinned_norm_seen[pinned_norm]}")
            else:
                pinned_norm_seen[pinned_norm] = prefix
            if pinned_opening and pinned_opening in pinned_opening_seen:
                issues.append(f"{prefix}:near_duplicate_pinned_comment_opening_matches_{pinned_opening_seen[pinned_opening]}")
            elif pinned_opening:
                pinned_opening_seen[pinned_opening] = prefix
        hashtags = [str(tag).lower() for tag in item.get("hashtags", []) or []]
        if hashtags and not (3 <= len(hashtags) <= 5):
            issues.append(f"{prefix}:hashtags_count_not_3_to_5")
        if len(hashtags) >= len(required_industry_tail) and hashtags[-len(required_industry_tail):] != required_industry_tail:
            issues.append(f"{prefix}:industry_hashtags_not_at_end")
        if hashtags and sum(1 for tag in hashtags if tag in generic_hashtags) > max(1, len(hashtags) // 2):
            issues.append(f"{prefix}:hashtags_too_generic")
        if hashtags:
            signature = " ".join(hashtags)
            key = (video_id, signature)
            if key in hashtag_signature_seen:
                issues.append(f"{prefix}:duplicate_hashtag_line_matches_{hashtag_signature_seen[key]}")
            else:
                hashtag_signature_seen[key] = prefix
    return issues


def validate(path: Path, accounts: list[str], requested_video_ids: list[str] | None = None) -> dict[str, Any]:
    data = load_json(path)
    vids = requested_video_ids if requested_video_ids else VIDEO_IDS
    expected = {(account_id, video_id) for account_id in accounts for video_id in vids}
    video_plan_pairs = pair_set(data.get("video_plan_candidates"))
    publish_pairs = pair_set(data.get("publish_copy_candidates"))
    candidate_copy_disabled = (
        data.get("candidate_copy_status") == "disabled_until_locked_final_edit_evidence"
        or str(data.get("pipeline_version", "")).startswith("2026-07-17-dynamic-short-series")
    )
    issues: list[str] = []
    missing_video_plan = sorted(expected - video_plan_pairs)
    missing_publish = sorted(expected - publish_pairs)
    extra_video_plan = sorted(video_plan_pairs - expected)
    extra_publish = sorted(publish_pairs - expected)
    if missing_video_plan:
        issues.append(f"missing_video_plan_candidates:{len(missing_video_plan)}")
    if missing_publish and not candidate_copy_disabled:
        issues.append(f"missing_publish_copy_candidates:{len(missing_publish)}")
    # Extra pairs are reported for audit but are not blocking: selected-video
    # production may validate a full or larger shard while only requesting one
    # playlist slot. Missing requested pairs remain blocking.
    issues.extend(validate_candidate_quality(data, expected))
    return {
        "status": "passed" if not issues else "failed",
        "path": str(path).replace("\\", "/"),
        "expected_pairs": len(expected),
        "video_plan_candidate_pairs": len(video_plan_pairs),
        "publish_copy_candidate_pairs": len(publish_pairs),
        "publish_copy_candidate_pairs_required": not candidate_copy_disabled,
        "missing_video_plan": [list(item) for item in missing_video_plan[:20]],
        "missing_publish_copy": [list(item) for item in missing_publish[:20]],
        "extra_video_plan": [list(item) for item in extra_video_plan[:20]],
        "extra_publish_copy": [list(item) for item in extra_publish[:20]],
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True)
    parser.add_argument("--accounts", required=True, help="Comma-separated actual requested account ids; no default all-8 validation.")
    parser.add_argument("--video-ids", default="", help="Comma-separated short_NNN ids and/or optional 04/05 ids.")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    accounts = [item.strip() for item in args.accounts.split(",") if item.strip()]
    requested_video_ids_raw = [item.strip() for item in (args.video_ids or "").split(",") if item.strip()]
    requested_video_ids = requested_video_ids_raw if requested_video_ids_raw else None
    result = validate(Path(args.path), accounts, requested_video_ids)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
