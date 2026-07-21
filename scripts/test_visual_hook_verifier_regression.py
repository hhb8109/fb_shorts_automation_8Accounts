#!/usr/bin/env python3
from __future__ import annotations

import json

from pathlib import Path

from visual_hook_verifier import load_json, validate_visual_result, RULES_PATH


def frames() -> list[dict]:
    return [
        {"frame_id": "VF-001", "timestamp_seconds": 10.0, "path": "a.jpg", "sha256": "a" * 64},
        {"frame_id": "VF-002", "timestamp_seconds": 10.2, "path": "b.jpg", "sha256": "b" * 64},
        {"frame_id": "VF-003", "timestamp_seconds": 10.4, "path": "c.jpg", "sha256": "c" * 64},
        {"frame_id": "VF-004", "timestamp_seconds": 10.7, "path": "d.jpg", "sha256": "d" * 64},
    ]


def literal_slap_result() -> dict:
    return {
        "literal_physical_action": True,
        "action_type": "slap",
        "confidence": 0.94,
        "detected_phases": [
            {"phase": "windup", "frame_id": "VF-001", "timestamp_seconds": 10.0},
            {"phase": "impact", "frame_id": "VF-002", "timestamp_seconds": 10.2},
            {"phase": "reaction", "frame_id": "VF-003", "timestamp_seconds": 10.4},
        ],
        "first_high_energy_frame_id": "VF-001",
        "peak_action_frame_id": "VF-002",
        "reaction_frame_id": "VF-003",
        "action_complete": True,
        "metaphorical_face_slap": False,
        "false_positive_risk": "low",
        "explanation": "Ordered windup, impact, and reaction.",
    }


def main() -> int:
    rules = load_json(RULES_PATH)
    cases: list[dict] = []

    passed = validate_visual_result(literal_slap_result(), frames(), 10.0, "slap", rules)
    cases.append({
        "name": "ordered_multiframe_literal_slap_passes",
        "ok": passed["status"] == "passed",
        "result": passed,
    })
    cases.append({
        "name": "local_visual_sources_are_formally_accepted",
        "ok": set(rules["formal_gate"]["accepted_visual_evidence_sources"]) == {
            "local_multiframe_verification",
            "local_multiframe_review",
        },
        "result": rules["formal_gate"]["accepted_visual_evidence_sources"],
    })
    cases.append({
        "name": "audio_sfx_reverse_recall_is_recall_only",
        "ok": (
            rules["candidate_recall"]["audio_sfx_reverse_recall_enabled"] is True
            and rules["candidate_recall"]["audio_peak_is_recall_only_not_certification"] is True
            and rules["candidate_recall"]["subtitle_absence_must_not_suppress_audio_recalled_action_candidates"] is True
            and rules["candidate_recall"]["audio_peak_candidate_window_before_seconds"] == 1.5
            and rules["candidate_recall"]["audio_peak_candidate_window_after_seconds"] == 2.5
            and "short_time_energy_spike" in rules["candidate_recall"]["audio_features_to_scan"]
            and "slap_or_hit" in rules["candidate_recall"]["target_sfx_event_types"]
            and rules["formal_gate"]["audio_peak_only_literal_action_is_blocking"] is True
            and rules["formal_gate"]["audio_recalled_candidates_require_multiframe_visual_certification"] is True
        ),
        "result": {
            "candidate_recall": rules["candidate_recall"],
            "formal_gate": rules["formal_gate"],
        },
    })
    verifier_source = (Path(__file__).resolve().parent / "visual_hook_verifier.py").read_text(encoding="utf-8")
    cases.append({
        "name": "frame_extraction_alone_cannot_pass",
        "ok": (
            "local_multiframe_visual_review_missing" in verifier_source
            and '"status": "passed" if len(selected_frames) >= 3 else "failed"' not in verifier_source
        ),
        "result": "local review artifact is required before pass certification",
    })

    metaphor = literal_slap_result()
    metaphor["literal_physical_action"] = False
    metaphor["metaphorical_face_slap"] = True
    metaphor["detected_phases"] = []
    metaphor["action_complete"] = False
    failed_metaphor = validate_visual_result(metaphor, frames(), 10.0, "slap", rules)
    cases.append({
        "name": "metaphorical_face_slap_fails_literal_gate",
        "ok": (
            failed_metaphor["status"] == "failed"
            and "metaphorical_face_slap_only" in failed_metaphor["issues"]
        ),
        "result": failed_metaphor,
    })

    delayed_frames = [
        {**frame, "timestamp_seconds": float(frame["timestamp_seconds"]) + 2.0}
        for frame in frames()
    ]
    delayed = validate_visual_result(literal_slap_result(), delayed_frames, 10.0, "slap", rules)
    cases.append({
        "name": "late_action_fails_opening_timing",
        "ok": (
            "high_energy_not_visible_by_0.5s" in delayed["issues"]
            and "peak_action_not_visible_by_1.5s" in delayed["issues"]
        ),
        "result": delayed,
    })

    status = "passed" if all(case["ok"] for case in cases) else "failed"
    print(json.dumps({"status": status, "cases": cases}, ensure_ascii=False, indent=2))
    return 0 if status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
