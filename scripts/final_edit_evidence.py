#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def _evidence_id(account_id: str, video_id: str, index: int, segment: dict[str, Any]) -> str:
    raw = "|".join(
        [
            account_id,
            video_id,
            str(segment.get("source_file", "")),
            str(segment.get("local_start_seconds", "")),
            str(segment.get("local_end_seconds", "")),
        ]
    )
    return f"E{index:02d}-{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:8].upper()}"


def build_video_evidence(account_id: str, video: dict[str, Any]) -> dict[str, Any]:
    video_id = str(video.get("video_id", ""))
    video_visual_verification = video.get("visual_verification")
    if not isinstance(video_visual_verification, dict):
        unit = video.get("opening_retention_unit")
        video_visual_verification = unit.get("visual_verification", {}) if isinstance(unit, dict) else {}
    evidence_items: list[dict[str, Any]] = []
    for index, segment in enumerate(video.get("segments", []) or [], start=1):
        if not isinstance(segment, dict):
            continue
        dialogues = []
        for item in segment.get("key_dialogues", []) or []:
            if isinstance(item, dict):
                text = str(item.get("text", "")).strip()
            else:
                text = str(item).strip()
            if text:
                dialogues.append(text)
        segment_visual_verification = segment.get("visual_verification")
        if not isinstance(segment_visual_verification, dict) and index == 1:
            segment_visual_verification = video_visual_verification
        if not isinstance(segment_visual_verification, dict):
            segment_visual_verification = {}
        visual_passed = segment_visual_verification.get("status") == "passed"
        verified_actions = []
        if visual_passed:
            action_type = str(segment_visual_verification.get("action_type", "") or "").strip()
            if action_type and action_type not in {"none", "non_physical_or_unverified"}:
                verified_actions.append(action_type)
        verified_reactions = []
        if visual_passed and segment_visual_verification.get("reaction_relative_seconds") is not None:
            verified_reactions.append("verified target or crowd reaction after the action peak")
        evidence_items.append(
            {
                "evidence_id": _evidence_id(account_id, video_id, index, segment),
                "episode_id": str(segment.get("episode_id", "")),
                "source_file": str(segment.get("source_file", "")).replace("\\", "/"),
                "local_start_seconds": segment.get("local_start_seconds"),
                "local_end_seconds": segment.get("local_end_seconds"),
                "subtitles": dialogues,
                "verified_characters": list(segment.get("characters_present", []) or []),
                "verified_objects": list(segment.get("objects_present", []) or []),
                "verified_actions": verified_actions,
                "verified_reactions": verified_reactions,
                "visual_evidence_source": str(
                    segment_visual_verification.get("visual_evidence_source", "subtitle_only")
                ),
                "visual_verification_status": str(
                    segment_visual_verification.get("status", "unverified")
                ),
                "visual_confidence": segment_visual_verification.get("confidence"),
                "visual_evidence_frames": list(
                    segment_visual_verification.get("evidence_frames", []) or []
                ),
                "reason": str(segment.get("reason", "")),
            }
        )
    verified_facts: list[str] = []
    for item in evidence_items:
        verified_facts.extend(item["subtitles"])
        verified_facts.extend(str(value) for key in ("verified_actions", "verified_reactions") for value in item[key])
    return {
        "account_id": account_id,
        "video_id": video_id,
        "account_angle": video.get("account_angle", ""),
        "opening_retention_unit": video.get("opening_retention_unit", {}),
        "reel_monetization_unit": video.get("reel_monetization_unit", {}),
        "evidence_items": evidence_items,
        "verified_facts": [value for value in verified_facts if value],
        "unsupported_claims": [],
    }


def build_job_evidence(job: dict[str, Any]) -> dict[str, Any]:
    account_id = str(job.get("account", {}).get("account_id", ""))
    return {
        "schema_version": "2026-07-19-verified-opening-unique-cta-v4",
        "drama_folder_name": str(job.get("drama", {}).get("drama_folder_name", "")),
        "account_id": account_id,
        "videos": [build_video_evidence(account_id, video) for video in job.get("videos", []) or []],
    }


def write_job_evidence(job: dict[str, Any], path: Path) -> Path:
    payload = build_job_evidence(job)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
