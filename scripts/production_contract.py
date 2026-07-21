#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "configs" / "formal_production_contract.json"
ALLOWLIST_PATH = ROOT / "configs" / "formal_script_allowlist.json"
SHORT_VIDEO_ID_PATTERN = re.compile(r"^short_(\d{3,})$")
LEGACY_SHORT_VIDEO_IDS = {
    "01_part1_hook",
    "02_part2_relationship_emotion",
    "03_part3_truth_clue",
}
LONG_CONVERSION_VIDEO_ID = "04_long_conversion_preview"
NARRATED_VIDEO_ID = "05_narrated_highlight"


@lru_cache(maxsize=1)
def contract() -> dict[str, Any]:
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8-sig"))


@lru_cache(maxsize=1)
def script_allowlist() -> dict[str, Any]:
    return json.loads(ALLOWLIST_PATH.read_text(encoding="utf-8-sig"))


def industry_hashtag_tail() -> list[str]:
    hashtag_contract = contract()["publish_copy"]["hashtags"]
    legacy_tail = hashtag_contract.get("industry_tags_required_at_end")
    if isinstance(legacy_tail, list):
        return list(legacy_tail)
    brand = str(hashtag_contract.get("brand_hashtag_must_be_last") or "#MoboReels").strip()
    return [brand]


def segment_count_range(video_id: str) -> tuple[int, int]:
    continuity = contract()["editorial_continuity"]
    values = continuity["segment_count_by_video_id"].get(video_id)
    if values is None and is_short_video_id(video_id):
        values = continuity.get("default_short_segment_count_range")
    if not isinstance(values, list) or len(values) != 2:
        raise KeyError(f"Missing segment-count contract for {video_id}")
    return int(values[0]), int(values[1])


def output_duration_range(video_id: str) -> tuple[float, float]:
    continuity = contract()["editorial_continuity"]
    values = continuity["output_duration_range_by_video_id"].get(video_id)
    if values is None and is_short_video_id(video_id):
        values = continuity.get("default_short_output_duration_range_seconds")
    if not isinstance(values, list) or len(values) != 2:
        raise KeyError(f"Missing output-duration contract for {video_id}")
    return float(values[0]), float(values[1])


def reel_monetization_contract() -> dict[str, Any]:
    value = contract().get("reel_monetization_gradient")
    if not isinstance(value, dict) or value.get("active") is not True:
        raise KeyError("Active reel_monetization_gradient contract is missing")
    return value


def short_emotion_unit(video_id: str) -> str:
    """Return the deterministic four-Reel role for a dynamic/legacy short id."""
    number = short_video_number(video_id)
    position = ((number - 1) % 4) + 1
    mapping = reel_monetization_contract().get("emotion_unit_by_cycle_position", {})
    value = str(mapping.get(str(position)) or "").strip()
    if not value:
        raise KeyError(f"Missing emotion-unit mapping for cycle position {position}")
    return value


def same_account_body_overlap_seconds_max() -> float:
    return float(reel_monetization_contract()["same_account_body_source_overlap_seconds_max"])


def short_raw_clip_seconds_max() -> float:
    return float(contract()["editorial_continuity"]["single_contiguous_raw_source_clip_seconds_max"])


def short_cta_duration_range() -> tuple[float, float]:
    values = reel_monetization_contract()["video_structure"]["black_cta_duration_seconds"]
    return float(values[0]), float(values[1])


def is_short_video_id(video_id: str) -> bool:
    value = str(video_id or "").strip()
    return bool(SHORT_VIDEO_ID_PATTERN.fullmatch(value)) or value in LEGACY_SHORT_VIDEO_IDS


def is_dynamic_short_video_id(video_id: str) -> bool:
    return bool(SHORT_VIDEO_ID_PATTERN.fullmatch(str(video_id or "").strip()))


def short_video_number(video_id: str) -> int:
    value = str(video_id or "").strip()
    match = SHORT_VIDEO_ID_PATTERN.fullmatch(value)
    if match:
        number = int(match.group(1))
        if number < 1:
            raise ValueError(f"Short video number must be positive: {video_id}")
        return number
    legacy = {
        "01_part1_hook": 1,
        "02_part2_relationship_emotion": 2,
        "03_part3_truth_clue": 3,
    }
    if value in legacy:
        return legacy[value]
    raise ValueError(f"Invalid short video id: {video_id}")


def generate_short_video_ids(count: int, start: int = 1) -> list[str]:
    if count < 1 or start < 1:
        raise ValueError("Short video count and start number must be positive.")
    return [f"short_{index:03d}" for index in range(start, start + count)]


def next_short_video_ids(existing_video_ids: list[str], count: int) -> list[str]:
    numbers = [
        short_video_number(video_id)
        for video_id in existing_video_ids
        if is_short_video_id(video_id)
    ]
    return generate_short_video_ids(count, start=(max(numbers, default=0) + 1))


def _collect_formal_video_ids(value: Any, output: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {"video_id", "delivered_video_ids", "last_delivery_video_ids", "selected_video_ids"}:
                _collect_formal_video_ids(item, output)
            elif isinstance(item, (dict, list)):
                _collect_formal_video_ids(item, output)
        return
    if isinstance(value, list):
        for item in value:
            _collect_formal_video_ids(item, output)
        return
    if isinstance(value, str) and is_short_video_id(value):
        output.add(value)


def discover_existing_short_video_ids(drama_folder_name: str) -> list[str]:
    """Find previously planned, rendered, delivered, or exported short IDs.

    This is the deterministic resolver behind the natural-language instruction
    "加剪N条". It intentionally reads project state only; it never changes a
    plan, output, registry, or source-usage ledger.
    """
    drama = str(drama_folder_name or "").strip()
    if not drama:
        raise ValueError("drama_folder_name is required")

    found: set[str] = set()
    json_paths: list[Path] = [ROOT / "qa_reports" / "delivery_registry.json"]
    for base in (ROOT / "codex_plans" / drama, ROOT / "render_jobs" / drama):
        if base.exists():
            json_paths.extend(base.rglob("*.json"))

    for path in json_paths:
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        if path.name == "delivery_registry.json":
            payload = (payload.get("dramas") or {}).get(drama, {})
        _collect_formal_video_ids(payload, found)

    ledger = ROOT / "qa_reports" / drama / "source_usage_ledger.jsonl"
    if ledger.exists():
        for line in ledger.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            try:
                _collect_formal_video_ids(json.loads(line), found)
            except json.JSONDecodeError:
                continue

    profiles_path = ROOT / "configs" / "storage_profiles.json"
    try:
        profiles = json.loads(profiles_path.read_text(encoding="utf-8-sig"))
        active = str(profiles.get("active_profile") or "")
        output_root: Path | None = Path(profiles["profiles"][active]["output_root"])
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        output_root = None
    if output_root is not None and output_root.exists():
        token_pattern = re.compile(r"\sS(\d{3,})\.mp4$", re.IGNORECASE)
        for path in output_root.rglob("*.mp4"):
            if drama.lower() not in str(path).lower():
                continue
            match = token_pattern.search(path.name)
            if match:
                found.add(f"short_{int(match.group(1)):03d}")

    return sorted(found, key=short_video_number)


def is_formal_video_id(video_id: str) -> bool:
    value = str(video_id or "").strip()
    return is_short_video_id(value) or value in {
        LONG_CONVERSION_VIDEO_ID,
        NARRATED_VIDEO_ID,
    }


def formal_video_kind(video_id: str) -> str:
    value = str(video_id or "").strip()
    if is_short_video_id(value):
        return "short"
    if value == LONG_CONVERSION_VIDEO_ID:
        return "long"
    if value == NARRATED_VIDEO_ID:
        return "narrated"
    raise ValueError(f"Unknown formal video id: {video_id}")


def formal_video_sort_key(video_id: str) -> tuple[int, int]:
    kind = formal_video_kind(video_id)
    if kind == "short":
        return 0, short_video_number(video_id)
    if kind == "long":
        return 1, 1
    return 2, 1


def output_file_token(video_id: str) -> str:
    kind = formal_video_kind(video_id)
    if kind == "short":
        return f"S{short_video_number(video_id):03d}"
    if kind == "long":
        return "L001"
    return "N001"


def current_contract_version() -> str:
    return str(contract().get("version", ""))


def normalize_project_relative(path: str | Path) -> str:
    value = Path(path)
    try:
        value = value.resolve().relative_to(ROOT.resolve())
    except (ValueError, OSError):
        pass
    return str(value).replace("\\", "/")


def formal_script_allowed(path: str | Path) -> bool:
    rel = normalize_project_relative(path)
    allowed = set(script_allowlist().get("formal_entrypoints", []))
    allowed.update(script_allowlist().get("formal_modules", []))
    return rel in allowed
