#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RULES_PATH = ROOT / "configs" / "visual_hook_verification_rules.json"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _clean_json_text(text: str) -> str:
    value = str(text or "").strip()
    if value.startswith("```"):
        value = re.sub(r"^```(?:json)?\s*", "", value, flags=re.I)
        value = re.sub(r"\s*```$", "", value)
    first = value.find("{")
    last = value.rfind("}")
    if first >= 0 and last > first:
        value = value[first : last + 1]
    return value


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def literal_action_hint(item: dict[str, Any], rules: dict[str, Any]) -> str:
    fields = [
        item.get("hook_category"),
        item.get("angle"),
        item.get("visible_event"),
        item.get("first_frame_description"),
        item.get("subtitle_or_visual_evidence"),
    ]
    first_3s = item.get("first_3s")
    if isinstance(first_3s, dict):
        fields.extend(
            [
                first_3s.get("visible_event"),
                first_3s.get("first_frame_description"),
                first_3s.get("hook_text"),
            ]
        )
    exclusive = item.get("00_3to10s_exclusive_hook_timecode")
    if isinstance(exclusive, dict):
        fields.extend(
            [
                exclusive.get("hook_category"),
                exclusive.get("subtitle_or_visual_evidence"),
            ]
        )
    text = " ".join(str(value or "") for value in fields).lower()
    metaphor_terms = rules["candidate_recall"].get("metaphorical_face_slap_terms", [])
    if any(str(term).lower() in text for term in metaphor_terms):
        return ""
    keywords = rules["candidate_recall"].get("literal_action_keywords", [])
    for keyword in keywords:
        if str(keyword).lower() in text:
            return "slap" if "slap" in str(keyword).lower() or "slap" in text else "generic_physical_action"
    return ""


def hook_source_range(item: dict[str, Any]) -> tuple[Path, float, float]:
    hook = item.get("00_3to10s_exclusive_hook_timecode")
    if not isinstance(hook, dict):
        unit = item.get("opening_retention_unit")
        hook = unit.get("hook_segment") if isinstance(unit, dict) else None
    if not isinstance(hook, dict):
        raise ValueError("hook_timecode_missing")
    source = Path(str(hook.get("source_file", "") or ""))
    start = float(hook.get("local_start_seconds"))
    end = float(hook.get("local_end_seconds"))
    if not source.exists():
        raise FileNotFoundError(f"hook_source_missing:{source}")
    if end <= start:
        raise ValueError("hook_timecode_invalid")
    return source, start, end


def extract_frames(
    video_path: Path,
    start_seconds: float,
    end_seconds: float,
    fps: float,
    output_dir: Path,
    max_frames: int,
    max_width: int,
    jpeg_quality: int,
) -> list[dict[str, Any]]:
    try:
        import cv2  # type: ignore
    except Exception as exc:
        raise RuntimeError("opencv-python is required for visual hook verification") from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"video_open_failed:{video_path}")
    source_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    if source_fps <= 0:
        cap.release()
        raise RuntimeError(f"video_fps_invalid:{video_path}")

    duration = max(0.0, end_seconds - start_seconds)
    requested_count = max(1, int(math.floor(duration * fps)) + 1)
    count = min(max_frames, requested_count)
    if count == 1:
        timestamps = [start_seconds]
    else:
        step = duration / (count - 1)
        timestamps = [start_seconds + index * step for index in range(count)]

    frames: list[dict[str, Any]] = []
    try:
        for index, timestamp in enumerate(timestamps):
            cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            height, width = frame.shape[:2]
            if width > max_width:
                scale = max_width / float(width)
                frame = cv2.resize(frame, (max_width, max(1, int(height * scale))), interpolation=cv2.INTER_AREA)
            path = output_dir / f"frame_{index:03d}_{timestamp:.3f}.jpg"
            encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)]
            if not cv2.imwrite(str(path), frame, encode_params):
                continue
            frames.append(
                {
                    "frame_id": f"VF-{index + 1:03d}",
                    "timestamp_seconds": round(timestamp, 3),
                    "path": str(path).replace("\\", "/"),
                    "sha256": sha256_file(path),
                }
            )
    finally:
        cap.release()
    if not frames:
        raise RuntimeError("frame_extraction_empty")
    return frames


def visual_prompt(action_hint: str, hook_start: float, frames: list[dict[str, Any]]) -> str:
    frame_index = [
        {
            "frame_id": frame["frame_id"],
            "timestamp_seconds": frame["timestamp_seconds"],
            "relative_to_hook_start_seconds": round(float(frame["timestamp_seconds"]) - hook_start, 3),
        }
        for frame in frames
    ]
    return (
        "You are a strict video action verifier. Analyze the ordered frames as one continuous sequence. "
        "Do not infer a physical action from subtitles or labels. Distinguish a literal slap/impact from a "
        "metaphorical face-slap, ordinary hand gestures, turning away, hugging, or camera cuts. "
        f"The requested action hint is {action_hint}. "
        "Return JSON only with: literal_physical_action:boolean, action_type:string, confidence:number 0-1, "
        "detected_phases:[{phase,frame_id,timestamp_seconds}], first_high_energy_frame_id:string, "
        "peak_action_frame_id:string, reaction_frame_id:string, action_complete:boolean, "
        "metaphorical_face_slap:boolean, false_positive_risk:low|medium|high, explanation:string. "
        "For a literal slap, look for ordered evidence of arm motion/windup, contact or near-contact, and "
        "the target's head/body reaction. If the sequence does not prove the action, return false. "
        "Frame timing metadata: "
        + json.dumps(frame_index, ensure_ascii=False)
    )


def call_visual_model(
    frames: list[dict[str, Any]],
    prompt: str,
    model: str,
    api_key: str,
    temperature: float,
) -> dict[str, Any]:
    raise RuntimeError("External visual model routing is disabled; use local multiframe artifacts.")


def load_local_visual_review(output_root: Path, rules: dict[str, Any]) -> dict[str, Any] | None:
    review_name = str(rules["artifacts"].get("local_review_filename") or "local_visual_review.json")
    review_path = output_root / review_name
    if not review_path.exists():
        return None
    payload = load_json(review_path)
    if not isinstance(payload, dict):
        raise ValueError(f"local_visual_review_invalid:{review_path}")
    return payload


def frame_lookup(frames: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(frame["frame_id"]): frame for frame in frames}


def validate_visual_result(
    result: dict[str, Any],
    frames: list[dict[str, Any]],
    hook_start: float,
    action_hint: str,
    rules: dict[str, Any],
) -> dict[str, Any]:
    thresholds = rules["verification_thresholds"]
    timing = rules["opening_timing"]
    lookup = frame_lookup(frames)
    issues: list[str] = []
    confidence = float(result.get("confidence", 0.0) or 0.0)
    literal = result.get("literal_physical_action") is True
    phases = result.get("detected_phases") if isinstance(result.get("detected_phases"), list) else []
    evidence_ids = {
        str(phase.get("frame_id"))
        for phase in phases
        if isinstance(phase, dict) and str(phase.get("frame_id")) in lookup
    }
    for key in ("first_high_energy_frame_id", "peak_action_frame_id", "reaction_frame_id"):
        frame_id = str(result.get(key, "") or "")
        if frame_id in lookup:
            evidence_ids.add(frame_id)

    if not literal:
        issues.append("literal_physical_action_not_confirmed")
    if action_hint == "slap" and str(result.get("action_type", "")).lower() != "slap":
        issues.append("literal_slap_not_confirmed")
    if result.get("metaphorical_face_slap") is True:
        issues.append("metaphorical_face_slap_only")
    if confidence < float(thresholds["literal_action_min_confidence"]):
        issues.append(f"visual_confidence_below_{thresholds['literal_action_min_confidence']}")
    if len(evidence_ids) < int(thresholds["minimum_supporting_frames"]):
        issues.append("insufficient_visual_evidence_frames")
    if len(phases) < int(thresholds["minimum_detected_phase_count"]):
        issues.append("insufficient_detected_action_phases")
    if result.get("action_complete") is not True:
        issues.append("physical_action_incomplete")

    relative_times: dict[str, float | None] = {}
    for key in ("first_high_energy_frame_id", "peak_action_frame_id", "reaction_frame_id"):
        frame = lookup.get(str(result.get(key, "") or ""))
        relative_times[key] = (
            round(float(frame["timestamp_seconds"]) - hook_start, 3) if frame else None
        )
    high_energy_at = relative_times["first_high_energy_frame_id"]
    peak_at = relative_times["peak_action_frame_id"]
    reaction_at = relative_times["reaction_frame_id"]
    if high_energy_at is None or high_energy_at < 0 or high_energy_at > float(timing["high_energy_visible_by_seconds_max"]):
        issues.append("high_energy_not_visible_by_0.5s")
    if peak_at is None or peak_at < 0 or peak_at > float(timing["physical_contact_or_peak_action_by_seconds_max"]):
        issues.append("peak_action_not_visible_by_1.5s")
    if thresholds.get("reaction_required_for_physical_action") and (
        reaction_at is None or reaction_at < 0 or reaction_at > float(timing["reaction_visible_by_seconds_max"])
    ):
        issues.append("reaction_not_visible_by_2.2s")

    evidence_frames = [lookup[frame_id] for frame_id in sorted(evidence_ids) if frame_id in lookup]
    return {
        "status": "passed" if not issues else "failed",
        "issues": issues,
        "literal_physical_action": literal,
        "action_type": str(result.get("action_type", "") or ""),
        "confidence": round(confidence, 4),
        "detected_phases": phases,
        "first_high_energy_relative_seconds": high_energy_at,
        "peak_action_relative_seconds": peak_at,
        "reaction_relative_seconds": reaction_at,
        "action_complete": result.get("action_complete") is True,
        "metaphorical_face_slap": result.get("metaphorical_face_slap") is True,
        "false_positive_risk": str(result.get("false_positive_risk", "") or ""),
        "explanation": str(result.get("explanation", "") or ""),
        "evidence_frames": evidence_frames,
    }


def verify_hook(
    *,
    video_path: Path,
    hook_start: float,
    hook_end: float,
    action_hint: str,
    output_root: Path,
    api_key: str,
    model: str | None = None,
    extract_only: bool = False,
) -> dict[str, Any]:
    rules = load_json(RULES_PATH)
    frame_rules = rules["frame_extraction"]
    timing = rules["opening_timing"]
    scan_start = max(0.0, hook_start)
    scan_end = min(hook_end, hook_start + float(rules["opening_timing"]["reaction_visible_by_seconds_max"]) + 0.3)
    frame_dir = output_root / rules["artifacts"]["frame_directory_name"] / "selected_start"
    frames = extract_frames(
        video_path,
        scan_start,
        scan_end,
        float(frame_rules["fine_scan_fps"]),
        frame_dir,
        int(frame_rules["max_frames_per_candidate"]),
        int(frame_rules["max_image_width"]),
        int(frame_rules["jpeg_quality"]),
    )
    artifact: dict[str, Any] = {
        "schema_version": rules["version"],
        "status": "frames_extracted" if extract_only else "pending",
        "source_file": str(video_path).replace("\\", "/"),
        "hook_start_seconds": hook_start,
        "hook_end_seconds": hook_end,
        "action_hint": action_hint,
        "frames": frames,
    }
    if extract_only:
        write_json(output_root / rules["artifacts"]["evidence_filename"], artifact)
        return artifact

    raw_result = load_local_visual_review(output_root, rules)
    if raw_result is None:
        validation = {
            "status": "failed",
            "issues": ["local_multiframe_visual_review_missing"],
            "literal_physical_action": False,
            "action_type": action_hint,
            "confidence": 0.0,
            "detected_phases": [],
            "first_high_energy_relative_seconds": None,
            "peak_action_relative_seconds": None,
            "reaction_relative_seconds": None,
            "action_complete": False,
            "metaphorical_face_slap": False,
            "false_positive_risk": "unknown",
            "explanation": (
                "Frames were extracted, but no local visual review artifact was supplied. "
                "Beidou-aligned rules forbid certifying literal physical-action Hooks from frame extraction alone."
            ),
            "evidence_frames": [],
        }
    else:
        validation = validate_visual_result(raw_result, frames, hook_start, action_hint, rules)
    artifact.update(
        {
            "status": validation["status"],
            "visual_verification": {
                **validation,
                "visual_evidence_source": "local_multiframe_verification",
            },
            "raw_model_result": {
                "provider": "local_model",
                "mode": "local_multiframe_review_artifact",
                "result": raw_result,
                "note": "No external vision model was called; the local review artifact was validated against Beidou timing and phase gates.",
            },
            "model_provenance": {
                "provider": "local_model",
                "model": "local_multiframe_review_artifact",
                "temperature": 0.0,
                "verification_mode": "beidou_aligned_multiframe_action_verification",
            },
        }
    )
    write_json(output_root / rules["artifacts"]["evidence_filename"], artifact)
    return artifact


def attach_candidate_visual_verification(
    candidate: dict[str, Any],
    drama_folder_name: str,
    api_key: str,
    model: str | None = None,
) -> dict[str, Any]:
    rules = load_json(RULES_PATH)
    root = Path(
        rules["artifacts"]["root_template"].format(drama_folder_name=drama_folder_name)
    )
    for item in candidate.get("video_plan_candidates", []) or []:
        if not isinstance(item, dict):
            continue
        action_hint = literal_action_hint(item, rules)
        unit = item.get("opening_retention_unit")
        if isinstance(unit, dict):
            unit["physical_action_hook"] = bool(action_hint)
            unit["hook_action_type"] = action_hint or "non_physical_or_unverified"
        if not action_hint:
            continue
        account_id = str(item.get("account_id", "") or "unknown_account")
        video_id = str(item.get("video_id", "") or "unknown_video")
        output_root = root / account_id / video_id
        try:
            source, start, end = hook_source_range(item)
            artifact = verify_hook(
                video_path=source,
                hook_start=start,
                hook_end=end,
                action_hint=action_hint,
                output_root=output_root,
                api_key=api_key,
                model=model,
            )
            verification = artifact.get("visual_verification", {})
        except Exception as exc:
            verification = {
                "status": "failed",
                "issues": [f"visual_verification_runtime_error:{type(exc).__name__}:{str(exc)[:240]}"],
                "visual_evidence_source": "visual_verification_failed",
                "confidence": 0.0,
                "evidence_frames": [],
            }
        item["visual_verification"] = verification
        if isinstance(unit, dict):
            unit["visual_verification"] = verification
    return candidate


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract and verify multiframe physical-action Hook evidence.")
    parser.add_argument("--source", required=True)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--end", type=float, required=True)
    parser.add_argument("--action", choices=["slap", "generic_physical_action"], required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--model")
    parser.add_argument("--extract-only", action="store_true")
    parser.add_argument("--api-key-env", default="")
    args = parser.parse_args()

    api_key = ""
    selected_model = args.model or "deterministic_multiframe_artifact"
    result = verify_hook(
        video_path=Path(args.source),
        hook_start=args.start,
        hook_end=args.end,
        action_hint=args.action,
        output_root=Path(args.output_root),
        api_key=api_key,
        model=selected_model,
        extract_only=args.extract_only,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status") in {"passed", "frames_extracted"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
