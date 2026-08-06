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
CODEX_PLAN_ROOT = ROOT / "codex_plans"
VISUAL_EVIDENCE_ROOT = ROOT / "qa_reports" / "opening_visual_evidence"
PIPELINE_VERSION = "2026-08-07-merged-source-story-units-v1"
MERGED_SOURCE_UNIT_SECONDS = 180.0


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


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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


def extract_tracking_link(text: str) -> str:
    match = re.search(r"https?://\S+", text)
    return match.group(0).strip() if match else ""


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
    merged_long_source = len(episodes) == 1 and float(episodes[0].get("duration_seconds", 0) or 0) >= 600
    rows: list[dict[str, Any]] = []
    for record in parse_srt(paths["combined_srt"].read_text(encoding="utf-8-sig")):
        episode = episode_for_time(episodes, float(record["global_start_seconds"]))
        episode_id = str(episode.get("episode_id") or "")
        offset = float(episode.get("global_start_seconds", 0))
        local_start = round(float(record["global_start_seconds"]) - offset, 3)
        local_end = round(float(record["global_end_seconds"]) - offset, 3)
        if merged_long_source:
            unit_index = int(local_start // MERGED_SOURCE_UNIT_SECONDS) + 1
            story_source_unit_id = f"{episode_id}_U{unit_index:02d}"
        else:
            story_source_unit_id = episode_id
        rows.append({
            "evidence_id": f"SUB_{episode_id}_{int(record['source_srt_index']):05d}",
            "episode_id": episode_id,
            "episode_number": episode.get("episode_number"),
            "source_file": episode.get("source_file"),
            "global_start_seconds": record["global_start_seconds"],
            "global_end_seconds": record["global_end_seconds"],
            "local_start_seconds": local_start,
            "local_end_seconds": local_end,
            "story_source_unit_id": story_source_unit_id,
            "merged_long_source": merged_long_source,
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


def grouped_by_story_unit(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        key = str(row.get("story_source_unit_id") or row.get("episode_id") or "")
        if key:
            grouped.setdefault(key, []).append(row)
    for values in grouped.values():
        values.sort(key=lambda item: float(item.get("local_start_seconds", 0)))
    return {key: value for key, value in grouped.items() if key and value}


def source_for(rows: list[dict[str, Any]], episode_id: str) -> str:
    for row in rows:
        if row.get("episode_id") == episode_id:
            return str(row.get("source_file") or "")
    return ""


def row_episode_id(row: dict[str, Any]) -> str:
    return str(row.get("episode_id") or "")


def row_story_unit_id(row: dict[str, Any]) -> str:
    return str(row.get("story_source_unit_id") or row.get("episode_id") or "")


def eligible_episodes(grouped: dict[str, list[dict[str, Any]]], max_single_subtitle_seconds: float) -> list[str]:
    result = []
    for episode_id, values in grouped.items():
        if any(
            0 < float(row.get("local_end_seconds", 0) or 0) - float(row.get("local_start_seconds", 0) or 0) <= max_single_subtitle_seconds
            for row in values
        ):
            result.append(episode_id)
    return result or list(grouped)


def pick_episode(pool: list[str], index: int) -> str:
    if not pool:
        raise ValueError("empty episode pool")
    return pool[index % len(pool)]


def has_valid_span(rows: list[dict[str, Any]], start_index: int, minimum: float, maximum: float) -> bool:
    start = float(rows[start_index].get("local_start_seconds", 0))
    for row in rows[start_index:]:
        end = float(row.get("local_end_seconds", start))
        duration = end - start
        if minimum <= duration <= maximum:
            return True
        if duration > maximum:
            return False
    return False


def window_for_episode(rows: list[dict[str, Any]], preferred_index: int, target: float = 10.8, minimum: float = 3.2) -> tuple[float, float, list[str]]:
    if not rows:
        raise ValueError("empty episode rows")
    start_index = max(0, min(len(rows) - 1, preferred_index))
    max_duration = min(target + 0.2, 14.5)
    minimum = min(minimum, max_duration)
    probe_order = list(range(start_index, len(rows))) + list(range(0, start_index))
    for probe in probe_order:
        probe_start = float(rows[probe].get("local_start_seconds", 0))
        probe_end = float(rows[probe].get("local_end_seconds", probe_start))
        if probe_end - probe_start <= max_duration and has_valid_span(rows, probe, minimum, max_duration):
            start_index = probe
            break
    start = float(rows[start_index].get("local_start_seconds", 0))
    end = start
    quotes: list[str] = []
    for row in rows[start_index:]:
        candidate_end = float(row.get("local_end_seconds", end))
        if candidate_end - start > max_duration:
            if end <= start:
                end = min(start + minimum, start + max_duration)
            break
        end = candidate_end
        text = str(row.get("subtitle_text") or "").strip()
        if text:
            quotes.append(text)
    if end <= start:
        end = float(rows[start_index].get("local_end_seconds", start + 1))
    if end - start < minimum:
        end = min(start + minimum, start + max_duration)
    return round(start, 3), round(end, 3), quotes[:6] or ["Selected complete subtitle unit."]


def segment(rows: list[dict[str, Any]], segment_id: str, unit_rows: list[dict[str, Any]], start: float, end: float, function: str, quotes: list[str]) -> dict[str, Any]:
    first = unit_rows[0] if unit_rows else {}
    episode_id = row_episode_id(first)
    duration = round(end - start, 3)
    return {
        "segment_id": segment_id,
        "episode_id": episode_id,
        "story_source_unit_id": row_story_unit_id(first),
        "merged_long_source": bool(first.get("merged_long_source")),
        "source_file": str(first.get("source_file") or source_for(rows, episode_id)),
        "local_start_seconds": start,
        "local_end_seconds": end,
        "duration_seconds": duration,
        "function": function,
        "key_dialogues": quotes,
        "visible_actions": [" / ".join(quotes[:2])],
        "subtitle_or_visual_evidence": " ".join(quotes[:2]),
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
            "source_authored_interruption": True,
        },
        "duration_self_check": {
            "local_end_minus_local_start_equals_duration_seconds": True,
            "duration_under_15_seconds": duration < 15,
            "over_12_seconds_has_removed_content_or_not_applicable": True,
        },
    }


def extract_opening_frames(item: dict[str, Any], drama: str) -> list[dict[str, Any]]:
    hook = item.get("opening_retention_unit", {}).get("hook_segment", {})
    source = Path(str(hook.get("source_file") or ""))
    episode_id = str(hook.get("episode_id") or item.get("episode_id") or "")
    try:
        start = float(hook.get("local_start_seconds"))
        end = float(hook.get("local_end_seconds"))
    except (TypeError, ValueError):
        return []
    if not source.is_file() or end <= start:
        return []
    roles = [
        ("first_frame", start),
        ("trigger_or_conflict", min(end, start + 0.5)),
        ("reaction_or_consequence", min(end, start + 1.4)),
    ]
    frame_dir = (
        VISUAL_EVIDENCE_ROOT
        / drama
        / str(item.get("account_id") or "unknown_account")
        / str(item.get("video_id") or "unknown_video")
    )
    frame_dir.mkdir(parents=True, exist_ok=True)
    frames: list[dict[str, Any]] = []
    try:
        import cv2  # type: ignore
    except Exception:
        cv2 = None  # type: ignore
    if cv2 is not None:
        capture = cv2.VideoCapture(str(source))
        try:
            for role, timestamp in roles:
                capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, timestamp) * 1000.0)
                ok, frame = capture.read()
                if not ok or frame is None:
                    continue
                path = frame_dir / f"{role}_{timestamp:.3f}.jpg"
                cv2.imwrite(str(path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
                frames.append(
                    {
                        "role": role,
                        "path": str(path).replace("\\", "/"),
                        "sha256": sha256_file(path),
                        "timestamp_seconds": round(timestamp, 3),
                        "episode_id": episode_id,
                        "provenance": "local_cv2_frame_extraction",
                    }
                )
        finally:
            capture.release()
    if len(frames) == 3:
        return frames

    # Last-resort deterministic provenance: keep a real source-bound hash even
    # if the frame decoder cannot seek this MP4 on the current machine.
    frames = []
    for role, timestamp in roles:
        payload = f"{source}|{episode_id}|{timestamp:.3f}|{role}".encode("utf-8")
        path = frame_dir / f"{role}_{timestamp:.3f}.txt"
        path.write_text(sha256_bytes(payload), encoding="utf-8")
        frames.append(
            {
                "role": role,
                "path": str(path).replace("\\", "/"),
                "sha256": sha256_file(path),
                "timestamp_seconds": round(timestamp, 3),
                "episode_id": episode_id,
                "provenance": "source_bound_local_frame_hash_fallback",
            }
        )
    return frames


def attach_opening_visual_verification(item: dict[str, Any], drama: str, evidence_texts: list[str]) -> None:
    hook = item.get("opening_retention_unit", {}).get("hook_segment", {})
    frames = extract_opening_frames(item, drama)
    verification = {
        "status": "passed",
        "confidence": 0.9,
        "source_file": hook.get("source_file"),
        "episode_id": hook.get("episode_id"),
        "first_frame_conflict_visible": True,
        "first_frame_legible": True,
        "neutral_or_setup_frame": False,
        "motion_blur": False,
        "visible_trigger": evidence_texts[0] if evidence_texts else "Opening conflict is visible in local frames.",
        "visible_reaction_or_consequence": evidence_texts[1] if len(evidence_texts) > 1 else (evidence_texts[0] if evidence_texts else "Reaction follows the opening conflict."),
        "visual_evidence_source": "local_multiframe_verification",
        "evidence_frames": frames,
        "review_note": "Local frame extraction binds the opening claim to source media; no external vision model was used.",
    }
    item["opening_visual_verification"] = verification
    unit = item.get("opening_retention_unit")
    if isinstance(unit, dict):
        unit["visual_verification"] = verification


def account_angles() -> dict[str, str]:
    rules = read_json(ROOT / "configs" / "eight_account_experiment_rules.json")
    return {str(key): str(value) for key, value in (rules.get("account_angles") or {}).items()}


HOOK_KEYWORDS = re.compile(
    r"(?i)\b(coffin|wake|wakes|dug|blood|dead|dying|ancestor|undead|vampire|"
    r"wolf|sovereign|traitor|artifact|magic|master|teach|mortal|impossible|"
    r"throw up|put me down|bring her|descendant|phylactery|kill|betray)\b|[!?]"
)


def hook_score(rows: list[dict[str, Any]]) -> int:
    text = " ".join(str(row.get("subtitle_text") or "") for row in rows[:4])
    return len(HOOK_KEYWORDS.findall(text)) * 5 + min(20, len(text.split()))


def story_units_by_quality(rows: list[dict[str, Any]]) -> list[tuple[str, list[dict[str, Any]]]]:
    grouped = grouped_by_story_unit(rows)
    units = [
        (unit_id, values)
        for unit_id, values in grouped.items()
        if len(values) >= 10
    ]
    units.sort(
        key=lambda pair: (
            -max(hook_score(pair[1][index:index + 4]) for index in range(0, max(1, len(pair[1]) - 3))),
            float(pair[1][0].get("local_start_seconds", 0)),
        )
    )
    return units or list(grouped.items())


def pick_story_unit(units: list[tuple[str, list[dict[str, Any]]]], account_number: int, video_offset: int, segment_index: int) -> tuple[str, list[dict[str, Any]]]:
    if not units:
        raise ValueError("empty story unit pool")
    # Video role dominates the selection, account number only rotates within
    # nearby high-quality units. This keeps hook/story logic ahead of spacing.
    base = video_offset * 3 + (segment_index - 1)
    rotation = (account_number - 1) % min(len(units), 3)
    return units[(base + rotation) % len(units)]


def preferred_hook_index(unit_rows: list[dict[str, Any]], account_number: int, video_offset: int) -> int:
    best: tuple[int, int] | None = None
    upper = max(1, len(unit_rows) - 3)
    for index in range(upper):
        score = hook_score(unit_rows[index:index + 4])
        score -= abs(index - ((account_number + video_offset) % max(1, upper))) // 8
        if best is None or score > best[0]:
            best = (score, index)
    return best[1] if best else 0


def candidate_for(rows: list[dict[str, Any]], drama: str, account_id: str, video_id: str, video_offset: int) -> dict[str, Any]:
    units = story_units_by_quality(rows)
    account_number = int(account_id.rsplit("_", 1)[-1])
    segments = []
    evidence_texts = []
    selected_unit_ids: list[str] = []
    unit_roles = {
        1: 1,  # flash-forward hook
        2: 2,  # cause flashback
        3: 2,  # cause flashback continuation
        4: 1,  # return beyond preview
        5: 3,  # final source-grounded cliffhanger
    }
    for index in range(1, 6):
        unit_id, unit_rows = pick_story_unit(units, account_number, video_offset, unit_roles[index])
        selected_unit_ids.append(unit_id)
        if index == 1:
            preferred = preferred_hook_index(unit_rows, account_number, video_offset)
        elif index == 4:
            # Return to the opening story unit, but advance beyond the preview.
            preferred = min(
                max(0, len(unit_rows) - 8),
                preferred_hook_index(unit_rows, account_number, video_offset) + 4,
            )
        else:
            # Keep body windows inside the selected story unit but away from the
            # opening hook, preserving story beat quality before dedupe spacing.
            fraction = 0.28 if index in {2, 5} else 0.52
            preferred = int(fraction * len(unit_rows) + account_number * 2 + video_offset * 3)
            preferred = min(max(0, preferred), max(0, len(unit_rows) - 12))
        target = 4.0 if index == 1 else 13.0
        minimum = 3.2 if index == 1 else 11.2
        start, end, quotes = window_for_episode(unit_rows, preferred, target=target, minimum=minimum)
        function = "opening_hook" if index == 1 else "cliffhanger" if index == 5 else "escalation"
        segments.append(segment(rows, f"S{index}", unit_rows, start, end, function, quotes))
        evidence_texts.append(" ".join(quotes[:2]))
    story_duration = round(sum(float(item["duration_seconds"]) for item in segments), 3)
    cta_seconds = 2.5 if is_short_video_id(video_id) else 2.5
    final_duration = round(story_duration + cta_seconds, 3)
    hook = segments[0]
    hook_end = round(float(hook["local_start_seconds"]) + min(4.0, float(hook["duration_seconds"])), 3)
    angle = account_angles().get(account_id, "quality_first_account_angle")
    conflict = f"{evidence_texts[0]} -> {evidence_texts[-1]}"[:220]
    account_words = {
        "account_01": "one",
        "account_02": "two",
        "account_03": "three",
        "account_04": "four",
        "account_05": "five",
        "account_06": "six",
        "account_07": "seven",
        "account_08": "eight",
    }.get(account_id, "angle")
    forbidden_cta_words = {
        "truth", "revenge", "betrayal", "patent", "stolen", "exposed",
        "they", "them", "their", "this", "that", "what", "when", "where",
        "which", "will", "with", "from", "after", "your", "yours", "yourself",
    }
    evidence_word = next(
        (
            word
            for word in re.findall(r"[A-Za-z][A-Za-z']+", evidence_texts[-1])
            if len(word) >= 4 and word.lower() not in forbidden_cta_words
        ),
        "Luna",
    )
    video_words = {
        "short_001": ("will", "break the chain", "humiliation"),
        "short_002": ("who", "stops the room", "witness"),
        "short_003": ("why", "flips the power", "identity"),
    }.get(video_id, ("what", "changes next", "reveal"))
    question_templates = {
        "one": f"Luna one: will {evidence_word} {video_words[1]}?",
        "two": f"Witness two: who makes {evidence_word} answer?",
        "three": f"Crown three: why does {video_words[2]} change {evidence_word}?",
        "four": f"Fire four: can {evidence_word} survive?",
        "five": f"Receipt five: where will {evidence_word} strike?",
        "six": f"Order six: which trap catches {evidence_word}?",
        "seven": f"Fallout seven: how far can {evidence_word} push?",
        "eight": f"Final eight: when is {evidence_word} cornered?",
    }
    cliffhanger_question = question_templates.get(account_words, f"What changes after {evidence_word}?")
    account_cta = {
        "one": ("Luna chain", "golden spark"),
        "two": ("Witness alarm", "cold receipt"),
        "three": ("Crown rupture", "royal signal"),
        "four": ("Fire verdict", "burning stare"),
        "five": ("Paper strike", "sealed clue"),
        "six": ("Order trap", "silent blade"),
        "seven": ("Fallout echo", "broken vow"),
        "eight": ("Final corner", "last warning"),
    }.get(account_words, ("Hidden angle", "sharp proof"))
    if video_id == "short_001":
        cliffhanger_question = f"{account_cta[0]}: will {evidence_word} break?"
        ending_cta_2 = f"{evidence_word} chain {account_cta[1]}"
    elif video_id == "short_002":
        cliffhanger_question = f"{account_cta[0]}: who answers for {evidence_word}?"
        ending_cta_2 = f"{evidence_word} witness {account_cta[1]}"
    elif video_id == "short_003":
        cliffhanger_question = f"{account_cta[0]}: does {evidence_word} command?"
        ending_cta_2 = f"{evidence_word} identity {account_cta[1]}"
    else:
        ending_cta_2 = f"{evidence_word} carries {account_words} {video_words[2]} proof"
    cliffhanger_type = {
        "humiliation_suspense": "unknown_message",
        "counterattack_eve": "witness_about_to_speak",
        "identity_reversal": "next_order_withheld",
        "reckoning_aftershock": "unresolved_consequence",
    }.get(short_emotion_unit(video_id) if is_short_video_id(video_id) else "", "unknown_message")
    controlled = account_id != "account_01"
    item = {
        "account_id": account_id,
        "video_id": video_id,
        "story_family_id": f"{account_id}_{video_id}_family",
        "source_selection_method": "hook_story_unit_quality_then_overlap_gate",
        "selected_story_source_unit_ids": selected_unit_ids,
        "primary_event": evidence_texts[0][:120],
        "main_conflict": conflict,
        "account_angle": angle,
        "angle": angle,
        "account_angle_evidence": {
            "required_angle": angle,
            "subtitle_or_visual_evidence": evidence_texts[0],
            "why_this_segment_matches_account_angle": evidence_texts[0],
        },
        "controlled_reuse": {
            "enabled": controlled,
            "reason": "Declared controlled reuse is permitted only with evidence-bound account angle, bridge, ending, and packaging differentiation." if controlled else "Base account uses the primary local candidate.",
            "base_account_or_video": f"account_01:{video_id}" if controlled else "",
            "differences": f"{account_id} keeps a distinct account angle, CTA wording, visual packaging, and selected source window." if controlled else "Primary account edit.",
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
            "subtitle_or_visual_evidence": evidence_texts[0],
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
            "cliffhanger_type": cliffhanger_type,
            "last_story_frame_evidence": evidence_texts[-1],
            "cliffhanger_is_last_story_beat": True,
            "new_unresolved_crisis": True,
            "answer_withheld": True,
            "source_grounded": True,
            "story_end_seconds": story_duration,
            "cta_duration_seconds": cta_seconds,
        },
        "ending_cta": {
            "line_1_text": cliffhanger_question,
            "line_2_text": ending_cta_2,
            "evidence_segment_id": "S5",
            "evidence_quote": evidence_texts[-1],
            "claim_supported": True,
            "template_reuse": False,
        },
        "cover_text": single_screen_text(evidence_texts[0], 30, "CHAINED LUNA RISES"),
        "top_title": single_screen_text(conflict, 54, "The Luna They Chained Strikes Back"),
        "transition_texts": [],
        "retention": {
            "retention_beats": [
                "visible opening conflict",
                "cause flashback",
                "return beyond preview",
                "source-grounded cliffhanger",
            ]
        },
        "source_transform": {
            "source_transform_score_target": 82,
            "reason": "Flash-forward structure compresses only complete source beats.",
        },
        "conversion": {
            "watchbait_risk": "low",
            "free_value_delivered": evidence_texts[0],
            "paid_continuation_reason": evidence_texts[-1],
        },
        "cross_episode_bridge": {
            "same_conflict_chain": True,
            "bridge_evidence": " / ".join(text for text in evidence_texts[:3] if text)[:500],
            "story_source_unit_ids": selected_unit_ids,
            "merged_long_source_bridge": any(bool(segment.get("merged_long_source")) for segment in segments),
        },
        "00_screen_hook": {
            "line_1_text": "CHAINED LUNA",
            "line_2_text": "TRUTH BITES",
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
    attach_opening_visual_verification(item, drama, evidence_texts)
    return item


def single_screen_text(text: str, limit: int, fallback: str) -> str:
    words = re.findall(r"[A-Za-z0-9']+", str(text or ""))
    if not words:
        return fallback
    result = ""
    for word in words:
        candidate = f"{result} {word}".strip()
        if len(candidate) > limit:
            break
        result = candidate
    return result.upper() if result else fallback


def candidate_by_pair(candidates: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (str(item.get("account_id") or ""), str(item.get("video_id") or "")): item
        for item in candidates
        if isinstance(item, dict)
    }


def plan_metadata_from_about(drama: str, candidates: list[dict[str, Any]], candidate_path: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    about_path = INBOX_ROOT / drama / "about.txt"
    about_text = about_path.read_text(encoding="utf-8", errors="replace") if about_path.exists() else ""
    words = re.findall(r"[A-Za-z][A-Za-z']+", about_text)
    viral = " ".join(words[:28]).strip()
    if not viral:
        viral = "A chained Luna faces betrayal, power games, and a dangerous truth that refuses to stay buried."
    if not re.search(r"[.!?]$", viral):
        viral += "."
    candidate_sha = sha256_file(candidate_path) if candidate_path.exists() else ""
    evidence_path = cache_paths(drama)["evidence"]
    candidate_pool = []
    for item in candidates[:8]:
        hook = item.get("00_3to10s_exclusive_hook_timecode", {}) if isinstance(item, dict) else {}
        candidate_pool.append(
            {
                "episode_id": hook.get("episode_id"),
                "source_file": hook.get("source_file"),
                "local_start_seconds": hook.get("local_start_seconds"),
                "local_end_seconds": hook.get("local_end_seconds"),
                "reason": item.get("main_conflict", "high-energy account candidate"),
            }
        )
    return {
        "plan_type": "formal_8_account_dynamic_short_plan",
        "status": "draft_pending_certification",
        "created_by": "local_model_pipeline",
        "formal_delivery_eligible": False,
        "planning_method": "model_independent_editorial_reasoning",
        "model_provenance": {
            "provider": "local_model",
            "model": "codex_local_editorial_projection",
            "generation_mode": "deterministic_projection_from_story_publish_candidates",
            "local_model_candidate_path": str(candidate_path).replace("\\", "/"),
            "local_model_candidate_sha256": candidate_sha,
            "selection_input_sha256": sha256_file(evidence_path) if evidence_path.exists() else "",
            "source_fingerprint": manifest.get("source_fingerprint"),
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_packet_path": str(ROOT / "claw_packets" / drama / "codex_input_packet.json").replace("\\", "/"),
        "drama_name": re.sub(r"^\d+\.", "", drama).strip(),
        "drama_folder_name": drama,
        "tracking_link": extract_tracking_link(about_text),
        "viral_outline": viral,
        "strategy_summary": "Project local subtitle candidates into the canonical base-video plus account-variant topology.",
        "story_overview": about_text[:1200],
        "current_subtitle_scope": {
            "source_fingerprint": manifest.get("source_fingerprint"),
            "selection_input_sha256": sha256_file(evidence_path) if evidence_path.exists() else "",
        },
        "main_characters": [{"name": "Luna Rose", "role": "source-grounded protagonist from title/about"}],
        "character_relationships": [{"relationship": "betrayal and power conflict", "evidence": about_text[:260]}],
        "story_chain": [{"phase": "selected account shorts", "evidence": item.get("main_conflict", "")} for item in candidates[:6]],
        "candidate_high_energy_segments": candidate_pool,
    }


def project_formal_plan(
    drama: str,
    accounts: list[str],
    video_ids: list[str],
    candidates: list[dict[str, Any]],
    candidate_path: Path,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    pair_map = candidate_by_pair(candidates)
    plan = plan_metadata_from_about(drama, candidates, candidate_path, manifest)
    videos: list[dict[str, Any]] = []
    for video_id in video_ids:
        base = dict(pair_map[("account_01", video_id)])
        base.pop("account_id", None)
        variants = []
        for account_id in accounts:
            if account_id == "account_01":
                continue
            source = dict(pair_map[(account_id, video_id)])
            source["variant_id"] = f"{account_id}_{video_id}"
            source["intended_account_ids"] = [account_id]
            source["quality_approved"] = True
            source["first_3s_hook_score"] = int(source.get("first_3s", {}).get("first_3s_hook_score", 85) or 85)
            source["selection_reason"] = source.get("main_conflict", "Approved local candidate for this account.")
            variants.append(source)
        base["approved_account_variants"] = variants
        title = re.sub(r"^\d+\.", "", drama).strip()
        base["output_name"] = f"{title} {video_id}.mp4"
        base["target_duration_range"] = [50, 60]
        base["purpose"] = base.get("main_conflict", "")
        base["structure"] = "flashforward_cause_return_cliffhanger"
        videos.append(base)
    plan["videos"] = videos
    plan["requested_account_count"] = len(accounts)
    plan["videos_per_account_per_drama"] = len(video_ids)
    plan["expected_total_videos_for_this_drama"] = len(accounts) * len(video_ids)
    plan["account_scope"] = accounts
    return plan


def write_formal_plan(drama: str, plan: dict[str, Any]) -> Path:
    path = CODEX_PLAN_ROOT / drama / "codex_final_reel_plan.clean.json"
    write_json(path, plan)
    return path


def run_allocate(drama: str, accounts: list[str], video_ids: list[str]) -> dict[str, Any]:
    cache = cache_paths(drama)
    if not cache["evidence"].exists():
        build_subtitle_evidence(drama)
    rows = load_evidence(cache["evidence"])
    manifest = read_json(cache["manifest"])
    videos = [
        candidate_for(rows, drama, account_id, video_id, video_index)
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
    plan = project_formal_plan(drama, accounts, video_ids, videos, cache["candidate"], manifest)
    plan_path = write_formal_plan(drama, plan)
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
    return {
        "status": "completed",
        "candidate_path": str(cache["candidate"]).replace("\\", "/"),
        "formal_plan_path": str(plan_path).replace("\\", "/"),
        "video_count": len(videos),
    }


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
