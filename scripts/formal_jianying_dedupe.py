#!/usr/bin/env python3
"""Formal Jianying account-effect bundle and low-opacity B-roll helpers."""

from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path
from typing import Any, Callable


ROOT = Path("D:/fb_shorts_automation_8Accounts")
OVERLAY_POOL = ROOT / "dedupe_assets" / "video_b_pool"
ACCOUNT_RULES_PATH = ROOT / "configs" / "account_dedupe_subtitle_filter_rules.json"
BASE_OVERLAY_OPACITY = 0.015
OVERLAY_TRACK = "DedupeOverlay"

EIGHT_ACCOUNT_OVERLAY_PROFILES = {
    1: {"group": "A_strong_hook", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
    2: {"group": "A_strong_hook", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
    3: {"group": "B_visual_packaging", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
    4: {"group": "B_visual_packaging", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
    5: {"group": "C_clean_low_effect", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
    6: {"group": "C_clean_low_effect", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
    7: {"group": "D_story_restructure", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
    8: {"group": "D_story_restructure", "visual_treatment": "uniform_1_5_percent_overlay", "overlay_opacity": 0.015},
}

VIDEO_ORDER = {
    "01_part1_hook": 0,
    "02_part2_relationship_emotion": 1,
    "03_part3_truth_clue": 2,
    "04_long_conversion_preview": 3,
    "05_narrated_highlight": 4,
}

# These three effects are common to every account. The former Dynamic Neon
# effect (resource 6755761739242934798) was removed by the user on 2026-07-15.
SHARED_EFFECT_SPECS = [
    {
        "name": "\u6d41\u5149\u63cf\u8fb9",
        "effect_id": "6699941",
        "resource_id": "7156203771352060424",
        "type": "face_effect",
        "category_id": "38389",
        "category_name": "",
        "path": "C:/Users/39066/AppData/Local/JianyingPro/User Data/Cache/effect/6699941/43de1121773eea81624460ed929b17e8",
        "algorithm_artifact_path": "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##/video_effect/multi_faces_algorithm/28030CDF-AC7E-4a6c-90A0-D7EEF39E0395",
        "adjust_params": [
            {"default_value": 0.85, "name": "effects_adjust_intensity", "value": 0.10},
            {"default_value": 0.33, "name": "effects_adjust_speed", "value": 0.15},
            {"default_value": 0.15, "name": "effects_adjust_size", "value": 0.15},
            {"default_value": 0.33, "name": "effects_adjust_range", "value": 0.33},
            {"default_value": 0.25, "name": "effects_adjust_background_animation", "value": 0.25},
            {"default_value": 0.0, "name": "effects_adjust_color", "value": 0.0},
        ],
    },
    {
        "name": "\u6298\u75d5 V",
        "effect_id": "1032418",
        "resource_id": "6925292438391099912",
        "type": "video_effect",
        "category_id": "10867",
        "category_name": "",
        "path": "C:/Users/39066/AppData/Local/JianyingPro/User Data/Cache/effect/1032418/1530211bc181cd4003243fa6265574db",
        "adjust_params": [{"default_value": 1.0, "name": "effects_adjust_texture", "value": 0.05}],
    },
    {
        "name": "\u8ff7\u5e7b\u70df\u96fe",
        "effect_id": "634089",
        "resource_id": "6719661667447214605",
        "type": "video_effect",
        "category_id": "7734",
        "category_name": "",
        "path": "C:/Users/39066/AppData/Local/JianyingPro/User Data/Cache/effect/634089/d03e2cc41acde9dd8e3eab333c43ba2c",
        "adjust_params": [
            {"default_value": 1.0, "name": "effects_adjust_background_animation", "value": 0.10}
        ],
    },
]

REMOVED_LEGACY_EFFECT_RESOURCE_IDS = {"6755761739242934798"}


def _id() -> str:
    return str(uuid.uuid4()).upper()


def account_border_effect_spec(account_index: int) -> dict[str, Any]:
    if not 1 <= account_index <= 8:
        raise RuntimeError(f"account_border_effect_requires_account_1_8:{account_index}")
    rules = json.loads(ACCOUNT_RULES_PATH.read_text(encoding="utf-8-sig"))
    for group in rules.get("account_groups", []):
        if account_index not in group.get("accounts", []):
            continue
        spec = group.get("border_effect")
        if not isinstance(spec, dict):
            break
        required = ("name", "resource_id", "effect_id", "path", "type", "category_id")
        missing = [field for field in required if not str(spec.get(field, "")).strip()]
        if missing:
            raise RuntimeError(
                f"account_border_effect_missing_fields:{account_index}:{','.join(missing)}"
            )
        return {
            **copy.deepcopy(spec),
            "category_name": str(spec.get("category_name", "")),
            "adjust_params": copy.deepcopy(spec.get("adjust_params", [])),
        }
    raise RuntimeError(f"account_border_effect_missing:{account_index}")


def effect_specs_for_account(account_index: int) -> list[dict[str, Any]]:
    return [*copy.deepcopy(SHARED_EFFECT_SPECS), account_border_effect_spec(account_index)]


def overlay_files() -> list[Path]:
    return [OVERLAY_POOL / f"{index}.mp4" for index in range(1, 9) if (OVERLAY_POOL / f"{index}.mp4").is_file()]


def select_overlay(
    drama_folder_name: str,
    account_index: int,
    video_id: str,
) -> tuple[Path, int, list[Path]]:
    del drama_folder_name, video_id  # Stable per-account mapping is intentional.
    files = overlay_files()
    if len(files) != 8:
        raise RuntimeError(f"formal_dedupe_overlay_pool_expected_8_found_{len(files)}")
    if not 1 <= account_index <= 8:
        raise RuntimeError(f"eight_account_overlay_mapping_requires_account_1_8:{account_index}")
    index = account_index - 1
    return files[index], index, files


def overlay_profile(account_index: int) -> dict[str, Any]:
    profile = EIGHT_ACCOUNT_OVERLAY_PROFILES.get(account_index)
    if profile is None:
        raise RuntimeError(f"eight_account_overlay_profile_requires_account_1_8:{account_index}")
    return {
        **profile,
        "overlay_opacity": float(profile.get("overlay_opacity", BASE_OVERLAY_OPACITY)),
    }


def add_formal_overlay(
    project: Any,
    *,
    drama_folder_name: str,
    account_index: int,
    video_id: str,
    timeline_duration_seconds: float,
    media_duration: Callable[[Path], float | None],
    seconds: Callable[[float], str],
) -> dict[str, Any]:
    selected, pool_index, files = select_overlay(drama_folder_name, account_index, video_id)
    profile = overlay_profile(account_index)
    overlay_opacity = float(profile["overlay_opacity"])
    source_duration = media_duration(selected)
    if source_duration is None or source_duration <= 0:
        raise RuntimeError(f"formal_dedupe_overlay_duration_unreadable:{selected}")
    target_start = 0.0
    clips = []
    while target_start < timeline_duration_seconds - 0.001:
        duration = min(float(source_duration), timeline_duration_seconds - target_start)
        segment = project.add_clip(
            str(selected),
            source_start=seconds(0),
            duration=seconds(duration),
            target_start=seconds(target_start),
            track_name=OVERLAY_TRACK,
        )
        if segment is None:
            raise RuntimeError(f"formal_dedupe_overlay_add_failed:{target_start:.3f}")
        segment.clip_settings.alpha = overlay_opacity
        segment.volume = 0.0
        clips.append(
            {
                "target_start_seconds": round(target_start, 3),
                "duration_seconds": round(duration, 3),
            }
        )
        target_start += duration
    return {
        "status": "planned",
        "track_name": OVERLAY_TRACK,
        "selected_video": str(selected).replace("\\", "/"),
        "pool_index": pool_index,
        "pool_size": len(files),
        "opacity": overlay_opacity,
        "base_opacity": BASE_OVERLAY_OPACITY,
        "experiment_profile": profile,
        "volume": 0.0,
        "clip_count": len(clips),
        "coverage_seconds": round(target_start, 3),
        "timeline_duration_seconds": round(timeline_duration_seconds, 3),
        "clips": clips,
    }


def _effect_material(spec: dict[str, Any], material_id: str) -> dict[str, Any]:
    return {
        "adjust_params": copy.deepcopy(spec.get("adjust_params", [])),
        "algorithm_artifact_path": spec.get("algorithm_artifact_path", ""),
        "apply_target_type": 2,
        "apply_time_range": None,
        "category_id": spec["category_id"],
        "category_name": spec.get("category_name", ""),
        "common_keyframes": [],
        "disable_effect_faces": [],
        "effect_id": spec["effect_id"],
        "formula_id": "",
        "id": material_id,
        "name": spec["name"],
        "path": spec["path"],
        "platform": "all",
        "render_index": 0,
        "request_id": "",
        "resource_id": spec["resource_id"],
        "source_platform": 0,
        "time_range": None,
        "track_render_index": 0,
        "type": spec["type"],
        "value": 1.0,
        "version": "",
    }


def _effect_track(
    material_id: str,
    duration_us: int,
    index: int,
    *,
    track_name: str,
) -> dict[str, Any]:
    return {
        "attribute": 0,
        "flag": 0,
        "id": _id(),
        "is_default_name": False,
        "name": track_name,
        "segments": [
            {
                "caption_info": None,
                "cartoon": False,
                "clip": None,
                "common_keyframes": [],
                "enable_adjust": False,
                "enable_color_correct_adjust": False,
                "enable_color_curves": True,
                "enable_color_match_adjust": False,
                "enable_color_wheels": True,
                "enable_lut": False,
                "enable_smart_color_adjust": False,
                "extra_material_refs": [],
                "group_id": "",
                "hdr_settings": None,
                "id": _id(),
                "intensifies_audio": False,
                "is_placeholder": False,
                "is_tone_modify": False,
                "keyframe_refs": [],
                "last_nonzero_volume": 1.0,
                "material_id": material_id,
                "render_index": 10999 + index,
                "responsive_layout": {
                    "enable": False,
                    "horizontal_pos_layout": 0,
                    "size_layout": 0,
                    "target_follow": "",
                    "vertical_pos_layout": 0,
                },
                "reverse": False,
                "source_timerange": None,
                "speed": 1.0,
                "target_timerange": {"duration": duration_us, "start": 0},
                "template_id": "",
                "template_scene": "default",
                "track_attribute": 0,
                "track_render_index": index,
                "uniform_scale": None,
                "visible": True,
                "volume": 1.0,
            }
        ],
        "track_render_index": index,
        "type": "effect",
    }


def _patch_payload(path: Path, specs: list[dict[str, Any]]) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    duration_us = int(payload["duration"])
    materials = []
    tracks = []
    for index, spec in enumerate(specs, start=1):
        material_id = _id()
        materials.append(_effect_material(spec, material_id))
        track_name = "AccountBorderEffect" if index == len(specs) else f"SharedEffect{index:02d}"
        tracks.append(
            _effect_track(
                material_id,
                duration_us,
                index,
                track_name=track_name,
            )
        )
    payload["materials"]["video_effects"] = materials
    payload["tracks"] = [
        track for track in payload["tracks"] if track.get("type") != "effect"
    ] + tracks
    path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def apply_and_validate_account_effects(
    draft_path: str | Path,
    account_index: int,
    overlay_plan: dict[str, Any] | None = None,
    *,
    require_overlay: bool = True,
) -> dict[str, Any]:
    root = Path(draft_path)
    specs = effect_specs_for_account(account_index)
    border_spec = specs[-1]
    missing_resources = [spec["path"] for spec in specs if not Path(spec["path"]).exists()]
    issues = [f"missing_effect_resource:{path}" for path in missing_resources]
    for name in ("draft_info.json", "draft_content.json"):
        path = root / name
        if path.exists():
            _patch_payload(path, specs)
    info_path = root / "draft_info.json"
    if not info_path.exists():
        issues.append("missing_draft_info_json")
        return {"status": "failed", "issues": issues}
    payload = json.loads(info_path.read_text(encoding="utf-8"))
    expected_duration = int(payload["duration"])
    effects = payload.get("materials", {}).get("video_effects", [])
    tracks = [track for track in payload.get("tracks", []) if track.get("type") == "effect"]
    overlay_tracks = [
        track for track in payload.get("tracks", []) if track.get("name") == OVERLAY_TRACK
    ]
    overlay_plan = overlay_plan or {}
    expected_resource_ids = [item["resource_id"] for item in specs]
    found_resource_ids = [item.get("resource_id") for item in effects]
    if found_resource_ids != expected_resource_ids:
        issues.append("formal_effect_materials_mismatch")
    if any(resource_id in REMOVED_LEGACY_EFFECT_RESOURCE_IDS for resource_id in found_resource_ids):
        issues.append("removed_legacy_effect_still_present")
    if len(tracks) != 4:
        issues.append("formal_effect_track_count_mismatch")
    border_tracks = [track for track in tracks if track.get("name") == "AccountBorderEffect"]
    if len(border_tracks) != 1:
        issues.append("account_border_effect_track_count_mismatch")
    for track in tracks:
        for segment in track.get("segments", []):
            if int(segment.get("target_timerange", {}).get("duration", -1)) != expected_duration:
                issues.append("formal_effect_duration_mismatch")
    if require_overlay:
        if len(overlay_tracks) != 1:
            issues.append("dedupe_overlay_track_count_mismatch")
        else:
            segments = overlay_tracks[0].get("segments", [])
            material_ids = {segment.get("material_id") for segment in segments}
            videos = {
                item.get("id"): item
                for item in payload.get("materials", {}).get("videos", [])
            }
            if not segments or any(material_id not in videos for material_id in material_ids):
                issues.append("dedupe_overlay_material_reference_invalid")
            for segment in segments:
                if float(segment.get("volume", -1)) != 0.0:
                    issues.append("dedupe_overlay_volume_not_zero")
                expected_alpha = float(overlay_plan.get("opacity", BASE_OVERLAY_OPACITY))
                alpha = float((segment.get("clip") or {}).get("alpha", -1))
                if abs(alpha - expected_alpha) > 0.0001:
                    issues.append("dedupe_overlay_opacity_mismatch")
            coverage_us = sum(
                int(segment.get("target_timerange", {}).get("duration", 0))
                for segment in segments
            )
            if abs(coverage_us - expected_duration) > 2_000:
                issues.append("dedupe_overlay_duration_mismatch")
    unique_issues = sorted(set(issues))
    return {
        "status": "passed" if not unique_issues else "failed",
        "issues": unique_issues,
        "effect_count": len(effects),
        "effect_track_count": len(tracks),
        "effect_resource_ids": found_resource_ids,
        "shared_effect_resource_ids": [item["resource_id"] for item in specs[:-1]],
        "account_border_effect": {
            "account_id": f"account_{account_index:02d}",
            "name": border_spec["name"],
            "resource_id": border_spec["resource_id"],
            "effect_id": border_spec["effect_id"],
            "path": border_spec["path"],
        },
        "overlay_required": require_overlay,
        "overlay_track_count": len(overlay_tracks),
        "overlay_plan": overlay_plan,
        "timeline_duration_seconds": expected_duration / 1_000_000,
    }
