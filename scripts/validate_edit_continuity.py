#!/usr/bin/env python3
from __future__ import annotations

import argparse
from difflib import SequenceMatcher
import json
import re
from pathlib import Path
from typing import Any

from production_contract import (
    is_dynamic_short_video_id,
    is_short_video_id,
    output_duration_range,
    segment_count_range,
    same_account_body_overlap_seconds_max,
    short_cta_duration_range,
    short_emotion_unit,
    short_raw_clip_seconds_max,
    short_video_number,
)
ALLOWED_OPENING_FUNCTIONS = {
    "hook",
    "opening_hook",
    "opening_retention_unit",
    "continuous_scene",
}
ENDING_BLACK_SCREEN_SECONDS = 2.5
FLASHFORWARD_SECONDS_MIN = 3.0
FLASHFORWARD_SECONDS_MAX = 5.0
STRONG_OPENING_CONFLICT_TYPES = {
    "physical_confrontation",
    "public_humiliation",
    "visible_threat",
    "evidence_reveal",
    "rescue_or_interruption",
    "status_reversal",
    "acute_emotional_collapse",
    "antagonist_attack",
    "high_stakes_reaction_with_visible_trigger",
}
DANGLING_DIALOGUE_TOKENS = {
    "a", "an", "the", "to", "of", "for", "and", "or", "but", "with", "from",
    "in", "on", "at", "by", "is", "are", "was", "were", "be", "being", "been",
    "my", "your", "his", "her", "their", "this", "that",
}
FORBIDDEN_GENERIC_CTA_LINES = {
    "betrayal",
    "patent",
    "revenge",
    "he lied",
    "truth",
    "she left",
    "exposed",
    "deal ends",
    "stolen",
    "no mercy",
    "the room went silent",
}
ACCEPTED_OPENING_VISUAL_EVIDENCE_SOURCES = {
    "local_multiframe_verification",
    "local_multiframe_review",
}
REQUIRED_OPENING_FRAME_ROLES = {
    "first_frame",
    "trigger_or_conflict",
    "reaction_or_consequence",
}
CTA_GENERIC_WORDS = {
    "a", "an", "and", "are", "be", "before", "did", "do", "does", "for",
    "from", "he", "her", "hers", "him", "his", "how", "i", "in", "is", "it",
    "its", "name", "next", "now", "of", "on", "or", "she", "still", "the",
    "their", "them", "they", "this", "to", "truth", "was", "were", "what",
    "when", "where", "which", "who", "why", "will", "with", "you", "your",
}
CLIFFHANGER_TYPES_BY_EMOTION = {
    "humiliation_suspense": {
        "unknown_arrival",
        "unknown_message",
        "new_danger",
        "unexplained_object",
        "unidentified_rescuer",
    },
    "counterattack_eve": {
        "identity_about_to_reveal",
        "document_about_to_open",
        "trump_card_about_to_reveal",
        "witness_about_to_speak",
    },
    "identity_reversal": {
        "punishment_command_withheld",
        "next_order_withheld",
    },
    "reckoning_aftershock": {
        "remaining_threat",
        "hidden_participant",
        "unresolved_consequence",
        "next_crisis",
    },
}


def _text(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def _normalized_words(value: Any) -> list[str]:
    return re.findall(r"[a-z0-9']+", _text(value).lower())


def _normalized_phrase(value: Any) -> str:
    return " ".join(_normalized_words(value))


def _contains_forbidden_cta_fragment(value: Any) -> bool:
    phrase = f" {_normalized_phrase(value)} "
    return any(
        f" {_normalized_phrase(fragment)} " in phrase
        for fragment in FORBIDDEN_GENERIC_CTA_LINES
    )


def _evidence_text_for_cta(
    segments: list[dict[str, Any]],
    cliffhanger_id: str,
    monetization: dict[str, Any],
) -> str:
    values = [
        monetization.get("cliffhanger_evidence"),
        monetization.get("last_story_frame_evidence"),
    ]
    for segment in segments:
        if _text(segment.get("segment_id")) != cliffhanger_id:
            continue
        values.extend(
            [
                segment.get("subtitle_or_visual_evidence"),
                segment.get("visual_evidence"),
                segment.get("verified_visual_fact"),
                segment.get("key_dialogues"),
                segment.get("subtitles"),
            ]
        )
    flattened: list[str] = []
    for value in values:
        if isinstance(value, list):
            flattened.extend(_text(item) for item in value)
        else:
            flattened.append(_text(value))
    return " ".join(part for part in flattened if part)


def _validate_opening_visual_verification(
    video: dict[str, Any],
    hook: dict[str, Any] | None,
    hook_start: float | None,
    prefix: str,
) -> list[str]:
    issues: list[str] = []
    verification = video.get("opening_visual_verification")
    if not isinstance(verification, dict):
        return [f"{prefix}:opening_visual_verification_missing"]
    if verification.get("status") != "passed":
        issues.append(f"{prefix}:opening_visual_verification_failed")
    try:
        confidence = float(verification.get("confidence", 0.0) or 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    if confidence < 0.85:
        issues.append(f"{prefix}:opening_visual_confidence_below_0.85")
    if verification.get("first_frame_conflict_visible") is not True:
        issues.append(f"{prefix}:opening_visual_conflict_not_visible_in_first_frame")
    if verification.get("first_frame_legible") is not True:
        issues.append(f"{prefix}:opening_visual_first_frame_not_legible")
    if verification.get("neutral_or_setup_frame") is not False:
        issues.append(f"{prefix}:opening_visual_neutral_or_setup_frame_forbidden")
    if verification.get("motion_blur") is not False:
        issues.append(f"{prefix}:opening_visual_motion_blur_forbidden")
    if not _text(verification.get("visible_trigger")):
        issues.append(f"{prefix}:opening_visual_trigger_missing")
    if not _text(verification.get("visible_reaction_or_consequence")):
        issues.append(f"{prefix}:opening_visual_reaction_or_consequence_missing")
    if _text(verification.get("visual_evidence_source")) not in ACCEPTED_OPENING_VISUAL_EVIDENCE_SOURCES:
        issues.append(f"{prefix}:opening_visual_evidence_source_invalid")
    if hook is not None:
        hook_source = _text(hook.get("source_file")).lower().replace("\\", "/")
        verification_source = _text(verification.get("source_file")).lower().replace("\\", "/")
        if hook_source and verification_source != hook_source:
            issues.append(f"{prefix}:opening_visual_source_mismatch")
        hook_episode = _text(hook.get("episode_id"))
        if hook_episode and _text(verification.get("episode_id")) != hook_episode:
            issues.append(f"{prefix}:opening_visual_episode_mismatch")
    frames = verification.get("evidence_frames")
    if not isinstance(frames, list) or len(frames) < 3:
        issues.append(f"{prefix}:opening_visual_evidence_frames_below_3")
        return issues
    roles = {_text(frame.get("role")) for frame in frames if isinstance(frame, dict)}
    if not REQUIRED_OPENING_FRAME_ROLES.issubset(roles):
        issues.append(f"{prefix}:opening_visual_frame_roles_incomplete")
    for index, frame in enumerate(frames, start=1):
        if not isinstance(frame, dict):
            issues.append(f"{prefix}:opening_visual_frame_{index}_invalid")
            continue
        if not _text(frame.get("path")) or not re.fullmatch(r"[0-9a-fA-F]{64}", _text(frame.get("sha256"))):
            issues.append(f"{prefix}:opening_visual_frame_{index}_provenance_invalid")
        try:
            float(frame.get("timestamp_seconds"))
        except (TypeError, ValueError):
            issues.append(f"{prefix}:opening_visual_frame_{index}_timestamp_invalid")
    first_frames = [
        frame for frame in frames
        if isinstance(frame, dict) and _text(frame.get("role")) == "first_frame"
    ]
    if hook_start is not None and first_frames:
        try:
            if abs(float(first_frames[0].get("timestamp_seconds")) - hook_start) > 0.15:
                issues.append(f"{prefix}:opening_visual_first_frame_not_at_hook_start")
        except (TypeError, ValueError):
            pass
    return issues


def _source_key(segment: dict[str, Any]) -> str:
    return _text(segment.get("source_file") or segment.get("episode_id")).lower().replace("\\", "/")


def _story_unit_key(segment: dict[str, Any]) -> str:
    return _text(
        segment.get("story_source_unit_id")
        or segment.get("source_file")
        or segment.get("episode_id")
    ).lower().replace("\\", "/")


def _segment_times(segment: dict[str, Any]) -> tuple[float, float]:
    start = float(segment.get("local_start_seconds"))
    end_value = segment.get("local_end_seconds")
    if end_value in (None, ""):
        end_value = start + float(segment.get("duration_seconds"))
    return start, float(end_value)


def _segment_dialogue(segment: dict[str, Any]) -> str:
    values = segment.get("key_dialogues")
    if isinstance(values, list):
        return _text(" ".join(str(value or "") for value in values))
    return _text(values)


def _dialogue_has_dangling_fragment(text: str) -> bool:
    value = _text(text)
    if not value:
        return False
    normalized = re.sub(r"[.!?…]+$", "", value).strip()
    if not normalized:
        return False
    tokens = re.findall(r"[A-Za-z']+", normalized.lower())
    return bool(tokens and tokens[-1] in DANGLING_DIALOGUE_TOKENS)


def _body_source_intervals(video: dict[str, Any]) -> list[tuple[str, float, float]]:
    monetization = video.get("reel_monetization_unit")
    preview_id = _text(monetization.get("flashforward_hook_segment_id")) if isinstance(monetization, dict) else ""
    intervals: list[tuple[str, float, float]] = []
    for segment in video.get("segments", []) or []:
        if not isinstance(segment, dict) or _text(segment.get("segment_id")) == preview_id:
            continue
        try:
            start, end = _segment_times(segment)
        except (TypeError, ValueError):
            continue
        source = _source_key(segment)
        if source and end > start:
            intervals.append((source, start, end))
    return intervals


def _overlap_seconds(
    left: list[tuple[str, float, float]],
    right: list[tuple[str, float, float]],
) -> float:
    total = 0.0
    for source_a, start_a, end_a in left:
        for source_b, start_b, end_b in right:
            if source_a == source_b:
                total += max(0.0, min(end_a, end_b) - max(start_a, start_b))
    return total


def _deterministic_final_duration(video: dict[str, Any], segments: list[dict[str, Any]]) -> float | None:
    """Calculate the executable final duration instead of trusting a model label."""
    explicit_final = video.get("final_duration_seconds")
    if explicit_final not in (None, "", 0):
        return float(explicit_final)

    timeline = video.get("timeline")
    main_track = timeline.get("main_track", []) if isinstance(timeline, dict) else []
    if isinstance(main_track, list) and main_track:
        ends: list[float] = []
        for item in main_track:
            if not isinstance(item, dict):
                continue
            start = float(item.get("target_start_seconds", 0.0) or 0.0)
            if item.get("target_end_seconds") not in (None, ""):
                ends.append(float(item["target_end_seconds"]))
            else:
                ends.append(start + float(item.get("duration_seconds", 0.0) or 0.0))
        if ends:
            return max(ends)

    if segments:
        story_seconds = 0.0
        for segment in segments:
            if not isinstance(segment, dict):
                continue
            try:
                start, end = _segment_times(segment)
            except (TypeError, ValueError):
                return None
            story_seconds += max(0.0, end - start)
        return story_seconds + ENDING_BLACK_SCREEN_SECONDS

    claimed = video.get("computed_maintrack_duration_seconds")
    if claimed in (None, ""):
        claimed = video.get("target_duration_seconds") or video.get("total_planned_duration_seconds")
    return float(claimed) if claimed not in (None, "", 0) else None


def validate_video(video: dict[str, Any], account_id: str = "") -> list[str]:
    video_id = _text(video.get("video_id")) or "unknown"
    prefix = f"{account_id}:{video_id}" if account_id else video_id
    issues: list[str] = []
    segments = video.get("segments")
    if not isinstance(segments, list):
        segments = []
    minimum, maximum = segment_count_range(video_id)
    if not minimum <= len(segments) <= maximum:
        issues.append(f"{prefix}:segment_count_{len(segments)}_expected_{minimum}-{maximum}")
    segment_ids = {
        _text(segment.get("segment_id"))
        for segment in segments
        if isinstance(segment, dict) and _text(segment.get("segment_id"))
    }
    if segments:
        first_function = _text(segments[0].get("function")).lower()
        if first_function not in ALLOWED_OPENING_FUNCTIONS:
            issues.append(f"{prefix}:first_segment_function_must_be_hook_or_continuous_scene")
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            issues.append(f"{prefix}:segment_{index + 1}_invalid")
            continue
        boundary = segment.get("boundary_validation")
        if not isinstance(boundary, dict):
            issues.append(f"{prefix}:segment_{index + 1}_boundary_validation_missing")
            continue
        if boundary.get("dialogue_complete") is not True:
            issues.append(f"{prefix}:segment_{index + 1}_dialogue_incomplete")
        if boundary.get("action_complete") is not True:
            issues.append(f"{prefix}:segment_{index + 1}_action_incomplete")
        if boundary.get("start_on_sentence_or_action_boundary") is not True:
            issues.append(f"{prefix}:segment_{index + 1}_start_boundary_invalid")
        if boundary.get("end_on_sentence_or_action_boundary") is not True:
            issues.append(f"{prefix}:segment_{index + 1}_end_boundary_invalid")
        dialogue = _segment_dialogue(segment)
        if _dialogue_has_dangling_fragment(dialogue) and boundary.get("source_authored_interruption") is not True:
            issues.append(f"{prefix}:segment_{index + 1}_dialogue_dangling_fragment")
        if is_short_video_id(video_id):
            try:
                start, end = _segment_times(segment)
                maximum_raw_clip = short_raw_clip_seconds_max()
                if end - start > maximum_raw_clip + 0.05:
                    issues.append(
                        f"{prefix}:segment_{index + 1}_raw_clip_{end - start:.3f}s_exceeds_"
                        f"{maximum_raw_clip:g}s"
                    )
            except (TypeError, ValueError, KeyError):
                issues.append(f"{prefix}:segment_{index + 1}_timecode_invalid")

    if is_short_video_id(video_id) and segments:
        episode_keys = [_story_unit_key(segment) for segment in segments if isinstance(segment, dict)]
        if len(set(episode_keys)) > 3:
            issues.append(f"{prefix}:short_video_source_episode_count_exceeds_3")
        if len(set(episode_keys)) > 1:
            bridge = video.get("cross_episode_bridge")
            if not isinstance(bridge, dict) or bridge.get("same_conflict_chain") is not True:
                issues.append(f"{prefix}:short_video_cross_episode_same_conflict_chain_unproven")
            if not isinstance(bridge, dict) or not _text(bridge.get("bridge_evidence")):
                issues.append(f"{prefix}:short_video_cross_episode_bridge_evidence_missing")
        # Explicit flash-forward, flashback, and return jumps are intentional in
        # the monetization structure. Their evidence and return path are checked
        # below instead of enforcing old adjacent/forward-only timecodes.

    duration_value = _deterministic_final_duration(video, segments)
    if duration_value not in (None, "", 0):
        try:
            duration = float(duration_value)
            duration_min, duration_max = output_duration_range(video_id)
            if not duration_min <= duration <= duration_max:
                issues.append(
                    f"{prefix}:final_duration_{duration:.3f}s_expected_{duration_min:g}-{duration_max:g}s"
                )
        except (TypeError, ValueError, KeyError):
            issues.append(f"{prefix}:final_duration_invalid")

    unit = video.get("opening_retention_unit")
    if not isinstance(unit, dict):
        return issues + [f"{prefix}:opening_retention_unit_missing"]
    required = (
        "hook_segment",
        "first_frame_high_energy",
        "first_frame_evidence",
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
    for field in required:
        if field not in unit:
            issues.append(f"{prefix}:opening_retention_unit_missing_{field}")
    hook = unit.get("hook_segment")
    hook_start: float | None = None
    if not isinstance(hook, dict):
        issues.append(f"{prefix}:hook_segment_missing")
    else:
        try:
            start = float(hook.get("local_start_seconds"))
            end = float(hook.get("local_end_seconds"))
            hook_start = start
            duration = end - start
            if duration < FLASHFORWARD_SECONDS_MIN:
                issues.append(f"{prefix}:hook_duration_below_{FLASHFORWARD_SECONDS_MIN:g}s")
            if duration > FLASHFORWARD_SECONDS_MAX + 0.05:
                issues.append(f"{prefix}:flashforward_preview_exceeds_{FLASHFORWARD_SECONDS_MAX:g}s")
        except (TypeError, ValueError):
            issues.append(f"{prefix}:hook_timecode_invalid")
        if not _text(hook.get("episode_id") or hook.get("source_file")):
            issues.append(f"{prefix}:hook_source_missing")
        if not _text(hook.get("subtitle_or_visual_evidence")):
            issues.append(f"{prefix}:hook_evidence_missing")
    issues.extend(
        _validate_opening_visual_verification(
            video,
            hook if isinstance(hook, dict) else None,
            hook_start,
            prefix,
        )
    )
    if unit.get("first_frame_high_energy") is not True:
        issues.append(f"{prefix}:first_frame_not_high_energy")
    if not _text(unit.get("first_frame_evidence")):
        issues.append(f"{prefix}:first_frame_evidence_missing")
    conflict_type = _text(unit.get("first_frame_conflict_type")).lower()
    if conflict_type not in STRONG_OPENING_CONFLICT_TYPES:
        issues.append(f"{prefix}:first_frame_conflict_type_not_strong")
    if not _text(unit.get("first_frame_visual_evidence")):
        issues.append(f"{prefix}:first_frame_visual_evidence_missing")
    if unit.get("first_frame_visually_legible") is not True:
        issues.append(f"{prefix}:first_frame_not_visually_legible")
    if unit.get("neutral_or_setup_frame") is not False:
        issues.append(f"{prefix}:neutral_or_setup_frame_forbidden")
    if unit.get("opening_motion_blur") is not False:
        issues.append(f"{prefix}:opening_motion_blur_forbidden")
    if unit.get("dialogue_only_without_visible_trigger") is not False:
        issues.append(f"{prefix}:dialogue_only_without_visible_trigger_forbidden")
    try:
        if float(unit.get("high_energy_visible_by_seconds")) > 0.5:
            issues.append(f"{prefix}:high_energy_not_visible_by_0.5s")
    except (TypeError, ValueError):
        issues.append(f"{prefix}:high_energy_visible_by_seconds_invalid")
    try:
        if float(unit.get("pre_hook_setup_seconds")) != 0.0:
            issues.append(f"{prefix}:pre_hook_setup_must_be_zero")
    except (TypeError, ValueError):
        issues.append(f"{prefix}:pre_hook_setup_seconds_invalid")
    if unit.get("physical_action_hook") is True:
        verification = video.get("visual_verification")
        if not isinstance(verification, dict):
            verification = unit.get("visual_verification")
        if not isinstance(verification, dict):
            issues.append(f"{prefix}:physical_action_visual_verification_missing")
        else:
            if verification.get("status") != "passed":
                issues.append(f"{prefix}:physical_action_visual_verification_failed")
            try:
                confidence = float(verification.get("confidence", 0.0) or 0.0)
            except (TypeError, ValueError):
                confidence = 0.0
            if confidence < 0.85:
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
            try:
                if float(verification.get("first_high_energy_relative_seconds", 99)) > 0.5:
                    issues.append(f"{prefix}:physical_action_high_energy_after_0.5s")
                if float(verification.get("peak_action_relative_seconds", 99)) > 1.5:
                    issues.append(f"{prefix}:physical_action_peak_after_1.5s")
                if float(verification.get("reaction_relative_seconds", 99)) > 2.2:
                    issues.append(f"{prefix}:physical_action_reaction_after_2.2s")
            except (TypeError, ValueError):
                issues.append(f"{prefix}:physical_action_visual_timing_invalid")

    if segments and isinstance(hook, dict):
        first = segments[0] if isinstance(segments[0], dict) else {}
        first_source = _text(first.get("source_file") or first.get("episode_id")).lower().replace("\\", "/")
        hook_source = _text(hook.get("source_file") or hook.get("episode_id")).lower().replace("\\", "/")
        try:
            starts_match = abs(float(first.get("local_start_seconds")) - float(hook.get("local_start_seconds"))) <= 0.05
        except (TypeError, ValueError):
            starts_match = False
        if not first_source or first_source != hook_source or not starts_match:
            issues.append(f"{prefix}:first_segment_must_match_hook_segment")

    timeline = video.get("timeline")
    if isinstance(timeline, dict):
        main_track = timeline.get("main_track")
        first_timeline_item = main_track[0] if isinstance(main_track, list) and main_track else {}
        try:
            timeline_start = float(first_timeline_item.get("target_start_seconds", -1))
        except (AttributeError, TypeError, ValueError):
            timeline_start = -1.0
        if not isinstance(first_timeline_item, dict) or first_timeline_item.get("type") != "atomic_clip" or timeline_start != 0.0:
            issues.append(f"{prefix}:timeline_must_open_directly_on_hook_at_0s")
        if isinstance(main_track, list) and any(
            isinstance(item, dict) and item.get("type") == "black_screen_transition"
            for item in main_track
        ):
            issues.append(f"{prefix}:automatic_intersegment_black_screen_forbidden")
        if is_short_video_id(video_id) and isinstance(main_track, list):
            story_clip_count = sum(
                1
                for item in main_track
                if isinstance(item, dict) and item.get("type") == "atomic_clip"
            )
            source_count = len(
                {
                    _story_unit_key(segment)
                    for segment in segments
                    if isinstance(segment, dict) and _story_unit_key(segment)
                }
            )
            bridge = video.get("cross_episode_bridge")
            cross_episode_valid = (
                source_count >= 2
                and isinstance(bridge, dict)
                and bridge.get("same_conflict_chain") is True
                and bool(_text(bridge.get("bridge_evidence")))
            )
            maximum_story_clips = 8
            if story_clip_count > maximum_story_clips:
                issues.append(
                    f"{prefix}:short_video_compiled_story_clip_count_{story_clip_count}_exceeds_{maximum_story_clips}"
                )
    if unit.get("hook_complete_dialogue_or_action") is not True:
        issues.append(f"{prefix}:hook_dialogue_or_action_incomplete")
    bridge = unit.get("context_bridge_segments")
    if not isinstance(bridge, list) or not bridge:
        issues.append(f"{prefix}:context_bridge_missing")
    else:
        bridge_ids = [_text(value) for value in bridge if _text(value)]
        missing_bridge_ids = [value for value in bridge_ids if value not in segment_ids]
        if missing_bridge_ids:
            issues.append(f"{prefix}:context_bridge_segment_not_in_final_timeline")
        bridge_positions = [
            index
            for index, segment in enumerate(segments)
            if isinstance(segment, dict) and _text(segment.get("segment_id")) in bridge_ids
        ]
        if bridge_positions and min(bridge_positions) > 1:
            issues.append(f"{prefix}:context_bridge_must_begin_in_first_or_second_segment")
    if unit.get("bridge_explains_hook") is not True:
        issues.append(f"{prefix}:bridge_does_not_explain_hook")
    if not _text(unit.get("hook_promise")):
        issues.append(f"{prefix}:hook_promise_missing")
    if not _text(unit.get("main_conflict")):
        issues.append(f"{prefix}:main_conflict_missing")
    if not _text(unit.get("hook_payoff_segment_id")):
        issues.append(f"{prefix}:hook_payoff_missing")
    elif _text(unit.get("hook_payoff_segment_id")) not in segment_ids:
        issues.append(f"{prefix}:hook_payoff_segment_not_in_final_timeline")
    if _text(unit.get("payoff_type")) not in {"partial_payoff", "full_payoff", "explicit_suspense"}:
        issues.append(f"{prefix}:payoff_type_invalid")
    if unit.get("unexplained_time_jump") is not False:
        issues.append(f"{prefix}:unexplained_time_jump")
    if unit.get("unexplained_character_switch") is not False:
        issues.append(f"{prefix}:unexplained_character_switch")

    if is_short_video_id(video_id):
        monetization = video.get("reel_monetization_unit")
        if not isinstance(monetization, dict):
            issues.append(f"{prefix}:reel_monetization_unit_missing")
            return issues
        required_monetization_fields = (
            "emotion_unit",
            "structure",
            "flashforward_hook_segment_id",
            "cause_flashback_segment_ids",
            "return_to_hook_segment_id",
            "cliffhanger_segment_id",
            "cliffhanger_question",
            "cliffhanger_evidence",
            "cliffhanger_is_last_story_beat",
            "new_unresolved_crisis",
            "answer_withheld",
            "source_grounded",
            "story_end_seconds",
            "cta_duration_seconds",
        )
        for field in required_monetization_fields:
            if field not in monetization:
                issues.append(f"{prefix}:reel_monetization_unit_missing_{field}")
        expected_emotion = short_emotion_unit(video_id)
        if _text(monetization.get("emotion_unit")) != expected_emotion:
            issues.append(f"{prefix}:emotion_unit_expected_{expected_emotion}")
        if _text(monetization.get("structure")) != "flashforward_cause_return_cliffhanger":
            issues.append(f"{prefix}:nonlinear_structure_invalid")
        id_fields = (
            "flashforward_hook_segment_id",
            "return_to_hook_segment_id",
            "cliffhanger_segment_id",
        )
        for field in id_fields:
            value = _text(monetization.get(field))
            if not value or value not in segment_ids:
                issues.append(f"{prefix}:{field}_not_in_final_segments")
        cause_ids = monetization.get("cause_flashback_segment_ids")
        if not isinstance(cause_ids, list) or not cause_ids:
            issues.append(f"{prefix}:cause_flashback_segment_ids_missing")
        elif any(_text(value) not in segment_ids for value in cause_ids):
            issues.append(f"{prefix}:cause_flashback_segment_not_in_final_segments")
        if not _text(monetization.get("cliffhanger_question")):
            issues.append(f"{prefix}:cliffhanger_question_missing")
        if not _text(monetization.get("cliffhanger_evidence")):
            issues.append(f"{prefix}:cliffhanger_evidence_missing")
        for field in ("cliffhanger_is_last_story_beat", "new_unresolved_crisis", "answer_withheld", "source_grounded"):
            if monetization.get(field) is not True:
                issues.append(f"{prefix}:{field}_must_be_true")
        try:
            cta_seconds = float(monetization.get("cta_duration_seconds"))
            cta_min, cta_max = short_cta_duration_range()
            if not cta_min <= cta_seconds <= cta_max:
                issues.append(f"{prefix}:cta_duration_{cta_seconds:.3f}s_expected_{cta_min:g}-{cta_max:g}s")
            story_end = float(monetization.get("story_end_seconds"))
            if duration_value not in (None, "", 0) and abs((float(duration_value) - story_end) - cta_seconds) > 0.35:
                issues.append(f"{prefix}:story_end_plus_cta_does_not_match_final_duration")
        except (TypeError, ValueError, KeyError):
            issues.append(f"{prefix}:cliffhanger_timing_invalid")
        if expected_emotion == "identity_reversal" and len({_story_unit_key(s) for s in segments if isinstance(s, dict)}) < 2:
            issues.append(f"{prefix}:identity_reversal_cross_episode_contrast_required")

        preview_id = _text(monetization.get("flashforward_hook_segment_id"))
        preview_index = next(
            (index for index, segment in enumerate(segments) if _text(segment.get("segment_id")) == preview_id),
            -1,
        )
        if preview_index != 0:
            issues.append(f"{prefix}:flashforward_preview_must_be_first_segment")
        if preview_index == 0:
            try:
                preview_start, preview_end = _segment_times(segments[0])
                if preview_end - preview_start > FLASHFORWARD_SECONDS_MAX + 0.05:
                    issues.append(f"{prefix}:cause_flashback_starts_after_{FLASHFORWARD_SECONDS_MAX:g}s")
            except (TypeError, ValueError, KeyError):
                pass

        cliffhanger_id = _text(monetization.get("cliffhanger_segment_id"))
        if not segments or _text(segments[-1].get("segment_id")) != cliffhanger_id:
            issues.append(f"{prefix}:cliffhanger_segment_must_be_final_segment")
        cliffhanger_type = _text(monetization.get("cliffhanger_type")).lower()
        allowed_types = CLIFFHANGER_TYPES_BY_EMOTION.get(expected_emotion, set())
        if cliffhanger_type not in allowed_types:
            issues.append(f"{prefix}:cliffhanger_type_invalid_for_{expected_emotion}")
        if not _text(monetization.get("last_story_frame_evidence")):
            issues.append(f"{prefix}:last_story_frame_evidence_missing")

        screen_hook = video.get("00_screen_hook") or video.get("screen_hook")
        if not isinstance(screen_hook, dict):
            issues.append(f"{prefix}:screen_hook_missing")
        else:
            if screen_hook.get("claim_supported") is not True:
                issues.append(f"{prefix}:screen_hook_claim_not_supported")
            evidence_ids = screen_hook.get("evidence_segment_ids")
            if not isinstance(evidence_ids, list) or not evidence_ids:
                issues.append(f"{prefix}:screen_hook_evidence_segment_ids_missing")
            elif any(_text(value) not in segment_ids for value in evidence_ids):
                issues.append(f"{prefix}:screen_hook_evidence_segment_not_in_final_segments")
            if preview_id and preview_id not in {_text(value) for value in evidence_ids or []}:
                issues.append(f"{prefix}:screen_hook_must_cover_visible_opening_preview")

        ending_cta = video.get("ending_cta")
        if not isinstance(ending_cta, dict):
            issues.append(f"{prefix}:ending_cta_missing")
        else:
            line_1 = _text(ending_cta.get("line_1_text"))
            line_2 = _text(ending_cta.get("line_2_text"))
            evidence_segment_id = _text(ending_cta.get("evidence_segment_id"))
            if not line_1 or not line_2:
                issues.append(f"{prefix}:ending_cta_two_evidence_lines_required")
            if _contains_forbidden_cta_fragment(line_1) or _contains_forbidden_cta_fragment(line_2):
                issues.append(f"{prefix}:ending_cta_generic_template_forbidden")
            if "the room went silent" in f"{line_1} {line_2}".lower():
                issues.append(f"{prefix}:ending_cta_fixed_suffix_forbidden")
            if ending_cta.get("template_reuse") is not False:
                issues.append(f"{prefix}:ending_cta_template_reuse_forbidden")
            if ending_cta.get("claim_supported") is not True:
                issues.append(f"{prefix}:ending_cta_claim_not_supported")
            if evidence_segment_id != cliffhanger_id:
                issues.append(f"{prefix}:ending_cta_must_bind_final_cliffhanger_segment")
            evidence_quote = _text(ending_cta.get("evidence_quote"))
            if not evidence_quote:
                issues.append(f"{prefix}:ending_cta_evidence_quote_missing")
            else:
                evidence_text = _evidence_text_for_cta(segments, cliffhanger_id, monetization)
                if _normalized_phrase(evidence_quote) not in _normalized_phrase(evidence_text):
                    issues.append(f"{prefix}:ending_cta_evidence_quote_not_found")
            cliffhanger_question = _text(monetization.get("cliffhanger_question"))
            if _normalized_phrase(line_1) != _normalized_phrase(cliffhanger_question):
                issues.append(f"{prefix}:ending_cta_line_1_must_equal_cliffhanger_question")
            evidence_specific_words = {
                word for word in _normalized_words(evidence_quote)
                if len(word) >= 4 and word not in CTA_GENERIC_WORDS
            }
            if evidence_specific_words and not (
                evidence_specific_words & set(_normalized_words(line_2))
            ):
                issues.append(f"{prefix}:ending_cta_line_2_not_evidence_specific")
    return issues


def collect_plan_videos(plan: dict[str, Any], accounts: list[str], video_ids: list[str]) -> list[tuple[str, dict[str, Any]]]:
    rows: list[tuple[str, dict[str, Any]]] = []
    requested = set(accounts)
    selected = set(video_ids)
    for base in plan.get("videos", []) or []:
        if not isinstance(base, dict) or str(base.get("video_id")) not in selected:
            continue
        if "account_01" in requested:
            rows.append(("account_01", base))
        for variant in base.get("approved_account_variants", []) or []:
            if not isinstance(variant, dict):
                continue
            intended = variant.get("intended_account_ids") or []
            if isinstance(intended, str):
                intended = [part.strip() for part in intended.split(",") if part.strip()]
            for account_id in intended:
                if account_id in requested:
                    item = {**base, **variant, "video_id": base.get("video_id"), "segments": variant.get("segments", [])}
                    rows.append((str(account_id), item))
    return rows


def validate_plan(plan: dict[str, Any], accounts: list[str], video_ids: list[str]) -> dict[str, Any]:
    rows = collect_plan_videos(plan, accounts, video_ids)
    found = {(account_id, str(video.get("video_id"))) for account_id, video in rows}
    expected = {(account_id, video_id) for account_id in accounts for video_id in video_ids}
    issues = [f"{account}:{video}:editorial_plan_pair_missing" for account, video in sorted(expected - found)]
    for account_id, video in rows:
        issues.extend(validate_video(video, account_id))
    cta_signatures: dict[str, tuple[str, str]] = {}
    for account_id, video in rows:
        ending_cta = video.get("ending_cta")
        if not isinstance(ending_cta, dict):
            continue
        signature = _normalized_phrase(
            f"{ending_cta.get('line_1_text', '')} {ending_cta.get('line_2_text', '')}"
        )
        if not signature:
            continue
        pair = (account_id, str(video.get("video_id")))
        if signature in cta_signatures:
            other_account, other_video = cta_signatures[signature]
            issues.append(
                f"{account_id}:{video.get('video_id')}:ending_cta_duplicate_template_of_"
                f"{other_account}:{other_video}"
            )
        else:
            for other_signature, (other_account, other_video) in cta_signatures.items():
                if SequenceMatcher(None, signature, other_signature).ratio() >= 0.82:
                    issues.append(
                        f"{account_id}:{video.get('video_id')}:ending_cta_near_duplicate_template_of_"
                        f"{other_account}:{other_video}"
                    )
                    break
            cta_signatures[signature] = pair
    for account_id in accounts:
        dynamic_rows = sorted(
            [
                video
                for row_account, video in rows
                if row_account == account_id
                and is_dynamic_short_video_id(str(video.get("video_id", "")))
            ],
            key=lambda video: short_video_number(str(video.get("video_id", ""))),
        )
        seed_rows = dynamic_rows[:4]
        if len(seed_rows) >= 2:
            families = [_text(video.get("story_family_id")) for video in seed_rows]
            events = [_text(video.get("primary_event")) for video in seed_rows]
            for index, value in enumerate(families):
                if not value:
                    issues.append(
                        f"{account_id}:{seed_rows[index].get('video_id')}:story_family_id_missing"
                    )
            for index, value in enumerate(events):
                if not value:
                    issues.append(
                        f"{account_id}:{seed_rows[index].get('video_id')}:primary_event_missing"
                    )
            if all(families) and len(set(families)) != len(families):
                issues.append(f"{account_id}:first_four_dynamic_shorts_story_family_duplicate")
            if all(events) and len(set(events)) != len(events):
                issues.append(f"{account_id}:first_four_dynamic_shorts_primary_event_duplicate")
        overlap_limit = same_account_body_overlap_seconds_max()
        for left_index, left_video in enumerate(dynamic_rows):
            for right_video in dynamic_rows[left_index + 1:]:
                overlap = _overlap_seconds(
                    _body_source_intervals(left_video),
                    _body_source_intervals(right_video),
                )
                if overlap > overlap_limit + 0.001:
                    issues.append(
                        f"{account_id}:{left_video.get('video_id')}:{right_video.get('video_id')}:"
                        f"same_account_body_overlap_{overlap:.3f}s_exceeds_{overlap_limit:g}s"
                    )
    return {
        "status": "passed" if not issues else "failed",
        "expected_pairs": len(expected),
        "validated_pairs": len(found),
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--accounts", required=True)
    parser.add_argument("--video-ids", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    accounts = [part.strip() for part in args.accounts.split(",") if part.strip()]
    video_ids = [part.strip() for part in args.video_ids.split(",") if part.strip()]
    result = validate_plan(plan, accounts, video_ids)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
