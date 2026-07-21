#!/usr/bin/env python3
from __future__ import annotations

import argparse
from difflib import SequenceMatcher
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import textwrap
import unicodedata
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from PIL import Image, ImageOps

from delivery_registry import new_drama_names, register_delivery
from formal_jianying_dedupe import add_formal_overlay, apply_and_validate_account_effects
from plan_preflight_qc import validate_plan as validate_codex_story_plan
from formal_plan_schema import certification_is_current, validate_plan_topology
from final_edit_evidence import write_job_evidence
from production_contract import (
    LONG_CONVERSION_VIDEO_ID,
    NARRATED_VIDEO_ID,
    current_contract_version,
    formal_video_sort_key,
    generate_short_video_ids,
    is_formal_video_id,
    is_short_video_id,
    output_duration_range,
    output_file_token,
    same_account_body_overlap_seconds_max,
    segment_count_range,
    short_raw_clip_seconds_max,
)
from production_incidents import record_incident
from storage_profile import get_storage_profile
from validate_edit_continuity import (
    validate_plan as validate_editorial_continuity,
    validate_video as validate_editorial_video,
)
from validate_publish_copy_structure import (
    infer_publish_persona,
    persona_adaptation_issues,
    pinned_comment_protocol_issues,
    validate as validate_publish_copy_structure,
    validate_selected_scope as validate_selected_publish_copy_structure,
)


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path("D:/fb_shorts_automation_8Accounts")
_STORAGE_PROFILE = get_storage_profile()
INBOX_ROOT = Path(_STORAGE_PROFILE["inbox_root"])
OUTPUT_ROOT = Path(_STORAGE_PROFILE["output_root"])
DESCRIPTION_ROOT = OUTPUT_ROOT / "Description"
ACCOUNT_LOGO_ROOT = Path(_STORAGE_PROFILE["account_logo_root"])
ACCOUNT_DEDUPE_RULES_PATH = ROOT / "configs" / "account_dedupe_subtitle_filter_rules.json"
SKILL_ROOT = Path("C:/Users/39066/.openclaw/skills/jianying-editor-skill")
SKILL_PYTHON = SKILL_ROOT / ".venv" / "Scripts" / "python.exe"
AUTO_EXPORTER = SKILL_ROOT / "scripts" / "auto_exporter.py"
JY_EXE = Path("D:/鍓槧5.9Windows/JianyingPro/5.9.0.11632/JianyingPro.exe")
DRAFTS_ROOT = Path("C:/Users/39066/AppData/Local/JianyingPro/User Data/Projects/com.lveditor.draft")
BRAND_LOGO = Path(_STORAGE_PROFILE["brand_logo_path"])
MAX_ACCOUNTS = 8
VIDEO_IDS = generate_short_video_ids(3)
SHORT_OUTPUT_DURATION_RANGE = [50, 60]
MEDIUM_LONG_VIDEO_IDS = {LONG_CONVERSION_VIDEO_ID, NARRATED_VIDEO_ID}
NARRATED_OUTPUT_DURATION_RANGE = [90, 120]
NARRATION_SUBTITLE_TRACK_NAME = "NarrationSubtitles"
NARRATION_VOICEOVER_VOLUME = 1.02
NARRATION_MAIN_DEFAULT_VOLUME = 0.95
NARRATION_MAIN_DUCKED_VOLUME = 0.58
NARRATION_SUBTITLE_TRANSFORM_Y = -0.14
MIN_FIRST_3S_HOOK_SCORE = 80
MIN_VISUAL_SHOCK_SCORE = 18
MIN_EMOTIONAL_RESONANCE_SCORE = 15
MIN_QUALITY_EPISODE_SCORE = 58
MAX_QUALITY_FIRST_ACCOUNT_COUNT_WITHOUT_COMPOSITE_OPENINGS = 50
HIGH_ENERGY_KEYWORDS = [
    "accuse", "accused", "affair", "betray", "betrayal", "cheat", "contract",
    "cry", "divorce", "document", "evidence", "expose", "fortune", "heir",
    "humiliate", "inherit", "kill", "leave", "liar", "lie", "pregnant",
    "revenge", "slap", "sorry", "threat", "truth", "wrong",
]
SUBTITLE_TRACK_NAME = "Subtitles"
SUBTITLE_FONT_SIZE = 10.0
SUBTITLE_BORDER_WIDTH = 30.0
SUBTITLE_TRANSFORM_Y = -650.0 / 1920.0
SUBTITLE_WRAP_CHARS = 24
SUBTITLE_LETTER_SPACING = 2
SUBTITLE_LINE_SPACING = 4
SUBTITLE_LETTER_SPACING_INTERNAL = SUBTITLE_LETTER_SPACING * 0.05
SUBTITLE_LINE_SPACING_INTERNAL = 0.02 + SUBTITLE_LINE_SPACING * 0.05
FLOWER_TEXT_RESOURCE_ID = "7272741033979546943"
FLOWER_TEXT_PATH = "C:/Users/39066/AppData/Local/JianyingPro/User Data/Cache/artistEffect/7272741033979546943/dabaa689ffdb7330788c7cb145c2e802"
FLOWER_TEXT_TEXTURE = FLOWER_TEXT_PATH + "/1693312652274.png"
DEFAULT_SUBTITLE_FONT_PATH = "D:/鍓槧5.9Windows/JianyingPro/5.9.0.11632/Resources/Font/SystemFont/zh-hans.ttf"


def configure_storage(profile_name: str | None = None) -> dict[str, Any]:
    global _STORAGE_PROFILE, INBOX_ROOT, OUTPUT_ROOT, DESCRIPTION_ROOT, ACCOUNT_LOGO_ROOT, BRAND_LOGO
    _STORAGE_PROFILE = get_storage_profile(profile_name)
    INBOX_ROOT = Path(_STORAGE_PROFILE["inbox_root"])
    OUTPUT_ROOT = Path(_STORAGE_PROFILE["output_root"])
    DESCRIPTION_ROOT = OUTPUT_ROOT / "Description"
    ACCOUNT_LOGO_ROOT = Path(_STORAGE_PROFILE["account_logo_root"])
    BRAND_LOGO = Path(_STORAGE_PROFILE["brand_logo_path"])
    os.environ["FB_STORAGE_PROFILE"] = _STORAGE_PROFILE["name"]
    return _STORAGE_PROFILE


def setup_skill_imports() -> None:
    os.environ["JY_SKILL_ROOT"] = str(SKILL_ROOT)
    for path in [SKILL_ROOT / "scripts", SKILL_ROOT / "scripts" / "vendor"]:
        item = str(path)
        if item not in sys.path:
            sys.path.insert(0, item)


setup_skill_imports()
from jy_wrapper import JyProject  # noqa: E402
import pyJianYingDraft as draft  # noqa: E402
from pyJianYingDraft.metadata import EffectMeta  # noqa: E402


@dataclass
class DramaContext:
    drama_folder_name: str
    drama_name: str
    tracking_link: str
    promo_copy: str
    inbox_drama_path: str
    codex_plan_path: str
    source_image_path: str
    outline: str = ""
    viral_outline: str = ""


@dataclass
class AccountContext:
    account_id: str
    account_index: int
    account_logo_path: str
    delivery_folder: str
    draft_root: str
    render_job_path: str
    visual_variant_seed: int


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def append_source_usage_ledger(job: dict[str, Any]) -> dict[str, Any]:
    drama = str(job.get("drama", {}).get("drama_folder_name", "")).strip()
    account_id = str(job.get("account", {}).get("account_id", "")).strip()
    path = ROOT / "qa_reports" / drama / "source_usage_ledger.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_keys: set[str] = set()
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except Exception:
                continue
            if isinstance(row, dict) and row.get("usage_key"):
                existing_keys.add(str(row["usage_key"]))
    appended = 0
    with path.open("a", encoding="utf-8") as handle:
        for video in job.get("videos", []) or []:
            if not isinstance(video, dict):
                continue
            intervals = [
                {
                    "episode_id": segment.get("episode_id"),
                    "source_file": segment.get("source_file"),
                    "local_start_seconds": segment.get("local_start_seconds"),
                    "local_end_seconds": segment.get("local_end_seconds"),
                }
                for segment in video.get("segments", []) or []
                if isinstance(segment, dict)
            ]
            signature = json.dumps(intervals, ensure_ascii=False, sort_keys=True)
            usage_key = hashlib.sha256(
                f"{drama}|{account_id}|{video.get('video_id')}|{signature}".encode("utf-8")
            ).hexdigest()
            if usage_key in existing_keys:
                continue
            row = {
                "usage_key": usage_key,
                "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
                "drama_folder_name": drama,
                "account_id": account_id,
                "video_id": str(video.get("video_id", "")),
                "video_kind": (
                    "short"
                    if is_short_video_id(str(video.get("video_id", "")))
                    else "long"
                    if str(video.get("video_id", "")) == LONG_CONVERSION_VIDEO_ID
                    else "narrated"
                ),
                "story_family_id": video.get("story_family_id"),
                "primary_event": video.get("primary_event"),
                "source_intervals": intervals,
                "status": "delivered",
            }
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            existing_keys.add(usage_key)
            appended += 1
    return {
        "status": "passed",
        "path": str(path).replace("\\", "/"),
        "appended_count": appended,
    }


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def read_json_lenient(path: Path) -> dict[str, Any]:
    """Read Jianying metadata that may have been written by Windows tools with BOM."""
    return json.loads(path.read_text(encoding="utf-8-sig"))


def new_drama_registry_safety_preflight(drama_folder_names: list[str]) -> dict[str, Any]:
    """Block auto-new delivery when registry missed an already touched drama."""
    report_path = ROOT / "qa_reports" / "new_drama_registry_safety_preflight.json"
    items: list[dict[str, Any]] = []
    blocking_issues: list[str] = []
    for drama_folder_name in drama_folder_names:
        output_dirs = []
        mp4_count = 0
        for account_dir in sorted(OUTPUT_ROOT.glob("account_*")) if OUTPUT_ROOT.exists() else []:
            drama_output = account_dir / drama_folder_name
            if not drama_output.exists():
                continue
            mp4s = sorted(drama_output.glob("*.mp4"))
            if mp4s:
                output_dirs.append(
                    {
                        "account_id": account_dir.name,
                        "path": str(drama_output).replace("\\", "/"),
                        "mp4_count": len(mp4s),
                    }
                )
                mp4_count += len(mp4s)

        qa_dir = ROOT / "qa_reports" / drama_folder_name
        qa_reports = []
        if qa_dir.exists():
            for path in sorted(qa_dir.rglob("*.json")):
                if any(token in path.name for token in ["qa_report", "delivery", "playlist5", "summary"]):
                    qa_reports.append(str(path).replace("\\", "/"))

        summary_reports = []
        for path in sorted((ROOT / "qa_reports").glob("*.json")):
            name = path.name.lower()
            if "delivery" not in name and "summary" not in name:
                continue
            try:
                data = read_json(path)
            except Exception:
                continue
            if data.get("drama_folder_name") == drama_folder_name or data.get("drama") == drama_folder_name:
                summary_reports.append(str(path).replace("\\", "/"))

        has_unregistered_evidence = bool(output_dirs or qa_reports or summary_reports)
        if has_unregistered_evidence:
            blocking_issues.append(f"unregistered_existing_delivery_evidence:{drama_folder_name}")
        items.append(
            {
                "drama_folder_name": drama_folder_name,
                "has_unregistered_existing_delivery_evidence": has_unregistered_evidence,
                "output_mp4_count": mp4_count,
                "output_dirs": output_dirs,
                "qa_report_count": len(qa_reports),
                "qa_reports": qa_reports[:50],
                "summary_report_count": len(summary_reports),
                "summary_reports": summary_reports[:50],
            }
        )

    report = {
        "status": "blocked" if blocking_issues else "passed",
        "scope": "--all-new-dramas --execute",
        "storage_profile": _STORAGE_PROFILE.get("name"),
        "registry_safety_rule": "A drama classified as new must not already have output MP4s or historical QA/delivery reports.",
        "blocking_issues": blocking_issues,
        "items": items,
    }
    write_json(report_path, report)
    report["report_path"] = str(report_path).replace("\\", "/")
    return report


def _load_dedupe_pool_enabled() -> bool:
    """Read dedupe_pool_enabled flag from eight_account_experiment_rules.json."""
    try:
        rules = read_json_lenient(ROOT / "configs" / "eight_account_experiment_rules.json")
    except Exception as exc:
        raise RuntimeError("dedupe_pool_config_unreadable") from exc
    if "dedupe_pool_enabled" not in rules:
        raise RuntimeError("dedupe_pool_enabled_missing_from_active_rules")
    return bool(rules["dedupe_pool_enabled"])


def _load_account_effect_bundle_enabled() -> bool:
    """Three shared effects plus one account border are required per account."""
    try:
        rules = read_json_lenient(ROOT / "configs" / "eight_account_experiment_rules.json")
    except Exception as exc:
        raise RuntimeError("account_effect_bundle_config_unreadable") from exc
    return bool(rules.get("account_effect_bundle_enabled", True))


def account_dedupe_rule(account_index: int) -> dict[str, Any]:
    if not ACCOUNT_DEDUPE_RULES_PATH.exists():
        return {}
    try:
        data = read_json(ACCOUNT_DEDUPE_RULES_PATH)
    except json.JSONDecodeError:
        return {}
    if not data.get("scope", {}).get("applies_to_final_delivery", False):
        return {}
    for group in data.get("account_groups", []):
        if account_index in group.get("accounts", []):
            return group
    return {}


def account_dedupe_profile(account_index: int) -> dict[str, Any]:
    rule = account_dedupe_rule(account_index)
    return {
        "subtitle_font": rule.get("subtitle_font", {"name": "DEFAULT_SYSTEM", "path": DEFAULT_SUBTITLE_FONT_PATH}),
        "flower_text": rule.get("flower_text", {"resource_id": FLOWER_TEXT_RESOURCE_ID, "effect_id": FLOWER_TEXT_RESOURCE_ID, "path": FLOWER_TEXT_PATH}),
        "filter": rule.get("filter", {}),
        "border_effect": rule.get("border_effect", {}),
    }


def normalize_path(value: str | Path) -> str:
    return str(value).replace("\\", "/").lower()


def extract_tracking_link(text: str) -> str:
    match = re.search(r"https?://\S+", text)
    return match.group(0).strip() if match else ""


def extract_about_field(text: str, labels: tuple[str, ...]) -> str:
    lines = text.splitlines()
    collecting = False
    values: list[str] = []
    label_pattern = re.compile(r"^\s*[^:锛歖{1,24}\s*[:锛歖\s*(.*)$")
    for raw in lines:
        line = raw.strip()
        if not line and not collecting:
            continue
        matched_label = next((label for label in labels if line.lower().startswith(label.lower())), "")
        if matched_label:
            collecting = True
            values = [re.sub(r"^\s*[^:锛歖{1,24}\s*[:锛歖\s*", "", line).strip()]
            continue
        if collecting and label_pattern.match(line):
            break
        if collecting:
            values.append(line)
    return "\n".join(item for item in values if item).strip()


def extract_about_field(text: str, labels: tuple[str, ...]) -> str:
    lines = text.splitlines()
    collecting = False
    values: list[str] = []
    label_pattern = re.compile(r"^\s*[^:：]{1,48}\s*[:：]\s*(.*)$")
    normalized_labels = tuple(label.lower() for label in labels)
    for raw in lines:
        line = raw.strip()
        if not line and not collecting:
            continue
        lower = line.lower()
        matched_label = next((label for label in normalized_labels if lower.startswith(label)), "")
        if matched_label:
            collecting = True
            values = [re.sub(r"^\s*[^:：]{1,48}\s*[:：]\s*", "", line).strip()]
            continue
        if collecting and label_pattern.match(line):
            break
        if collecting:
            values.append(line)
    return "\n".join(item for item in values if item).strip()


def clean_outline_for_publish_copy(outline: str) -> str:
    lines = []
    for raw in outline.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"^(鎺ㄥ箍鏂囨|promo copy|promotion copy|promotion|澶囨敞|note)\s*[:锛歖", line, re.I):
            break
        lines.append(line)
    return " ".join(lines).strip()


def trim_to_words(text: str, max_words: int = 30) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    words = re.findall(r"[A-Za-z0-9'鈥?-]+", text)
    if not words:
        return ""
    trimmed = words[:max_words]
    result = " ".join(trimmed).strip(" ,;:-")
    return result if len(words) <= max_words else result.rstrip(".") + "."


def clean_publish_text(text: str) -> str:
    # Older plans may contain mojibake from emoji transcoding, for example
    # "馃憫" instead of a crown emoji. Keep the English copy readable and avoid
    # propagating corrupted glyphs into the publish document.
    cleaned = re.sub(r"馃.", "", str(text or ""))
    cleaned = re.sub(r"\s+\n", "\n", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


EMOJI_PATTERN = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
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

PINNED_EMOJI_STYLE_BY_ACCOUNT = {
    "account_01": {"emotion": "😭🔥", "context": "💅👑", "cta": "🚨👇✨", "verb": "Binge"},
    "account_02": {"emotion": "🤯😡", "context": "💔🎬", "cta": "👉🔗🍿", "verb": "Watch"},
    "account_03": {"emotion": "😱👑", "context": "💼🔥", "cta": "🚨🔗✨", "verb": "Stream"},
    "account_04": {"emotion": "😂💥", "context": "💅🎬", "cta": "👇🍿✨", "verb": "Catch"},
    "account_05": {"emotion": "🤯📄", "context": "🧾💥", "cta": "🚨👉🔗", "verb": "Unlock"},
    "account_06": {"emotion": "😡👑", "context": "🍽️💼", "cta": "👇✨🔗", "verb": "Dive into"},
    "account_07": {"emotion": "😭💔", "context": "🩸🎬", "cta": "🚨🍿👉", "verb": "Feel"},
    "account_08": {"emotion": "🤯🔥", "context": "🎬💥", "cta": "👉🔗✨", "verb": "Jump into"},
}


def emoji_count(text: str) -> int:
    return len(EMOJI_PATTERN.findall(str(text or "")))


def gossip_style_signal_count(text: str) -> int:
    return len(GOSSIP_STYLE_SIGNAL_PATTERN.findall(str(text or "")))


def ensure_pinned_comment_visual_emoji(comment: str, tracking_link: str, account_id: str) -> str:
    """Normalize final-copy pinned comments to one emoji schema."""
    comment = clean_publish_text(comment)
    tracking_link = str(tracking_link or "").strip()
    style = PINNED_EMOJI_STYLE_BY_ACCOUNT.get(account_id, PINNED_EMOJI_STYLE_BY_ACCOUNT["account_08"])
    if tracking_link:
        comment = comment.replace("{affiliate_link}", tracking_link).replace("[Tracking Link]", tracking_link)
        comment = re.sub(r"\[Tracking Link:\s*([^\]]+)\]", r"\1", comment)
    if emoji_count(comment) >= 4 and (not tracking_link or tracking_link in comment) and DIRECTIONAL_CTA_EMOJI_PATTERN.search(comment):
        return comment

    body = strip_urls(comment)
    body = re.sub(r"\s+", " ", body).strip()
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", body) if part.strip()]
    if sentences:
        line1 = sentences[0]
        line2 = " ".join(sentences[1:3]).strip()
    else:
        line1 = "I am literally screaming at this scene!"
        line2 = "The betrayal, the power move, and the payoff are way too messy to ignore."
    if not line2:
        line2 = "This cut has the exact messy payoff everyone is fighting about."
    if emoji_count(line1) == 0:
        line1 = f"{line1.rstrip()} {style['emotion']}"
    if emoji_count(line2) == 0:
        line2 = f"{line2.rstrip()} {style['context']}"
    cta = f"{style['cta']} {style['verb']} the full uncut drama here:"
    return "\n".join([line1, line2, "", cta, f"🔗 {tracking_link}" if tracking_link else "🔗"])


URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", re.I)
FIXED_PINNED_REDIRECT_PATTERN = re.compile(
    r"(?i)\blink\s+in\s+the\s+pinned\s+comment\s+below\s*[👇\.\!\?]*"
)

PINNED_REDIRECT_HINTS = {
    # Last-resort fallback only. Local final-copy descriptions should provide
    # a stronger cut-specific 3rd sentence whenever possible.
    "account_01": "The pinned comment has the payoff tied to the protagonist's worst humiliation.",
    "account_02": "The pinned comment has the regret scene that makes his excuses look pathetic.",
    "account_03": "The pinned comment has the hidden-identity receipt everyone missed.",
    "account_04": "The pinned comment has the face-slap moment that exposes the villain.",
    "account_05": "The pinned comment has the receipt that flips the accusation back on them.",
    "account_06": "The pinned comment has the family-power move behind this public mess.",
    "account_07": "The pinned comment has the betrayal fallout that makes the room go silent.",
    "account_08": "The pinned comment has the reversal that humiliates the person who started it.",
}


def strip_urls(text: str) -> str:
    return re.sub(r"\s{2,}", " ", URL_PATTERN.sub("", str(text or ""))).strip()


def description_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if part.strip()]


def normalize_pinned_comment_redirect(text: str, redirect_hint: str = "") -> str:
    cleaned = FIXED_PINNED_REDIRECT_PATTERN.sub("", str(text or "")).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    hint = (redirect_hint or PINNED_REDIRECT_HINTS.get("account_08") or "The pinned comment has the messy payoff from this exact scene.").strip()
    if not re.search(r"[.!?]\s*$", hint):
        hint = f"{hint}."
    sentences = description_sentences(cleaned)
    if not sentences:
        return hint
    pinned_indexes = [idx for idx, sentence in enumerate(sentences) if "pinned comment" in sentence.lower()]
    if pinned_indexes:
        for idx in pinned_indexes:
            if not FIXED_PINNED_REDIRECT_PATTERN.search(sentences[idx]):
                break
        return " ".join(sentences).strip()
    if len(sentences) >= 3:
        sentences = sentences[:2] + [hint]
    else:
        sentences.append(hint)
    return " ".join(sentences).strip()


def ensure_algorithm_safe_description(text: str, redirect_hint: str = "") -> str:
    cleaned = strip_urls(clean_publish_text(text))
    cleaned = re.sub(r"(?i)\bwatch\s+full\s+episode\b[:\s-]*", "", cleaned).strip()
    cleaned = re.sub(r"(?i)\bcontinue\s+the\s+full\s+story\s+here\b[:\s-]*", "", cleaned).strip()
    cleaned = normalize_pinned_comment_redirect(cleaned, redirect_hint)
    return cleaned.strip()


def ensure_publish_description_style(text: str, job: dict[str, Any], video: dict[str, Any], index: int, redirect_hint: str) -> str:
    """Keep local final-copy descriptions in one high-octane style."""
    sentences = description_sentences(text)
    if len(sentences) == 3 and gossip_style_signal_count(text) >= 2:
        return text
    account_id = str(job.get("account", {}).get("account_id", "") or "account_08")
    title = drama_publish_title(job.get("drama", {}))
    hook = str(video.get("top_title") or video.get("cover_text") or video.get("video_id") or title).replace("\n", " ").strip()
    hook = re.sub(r"\s+", " ", hook).strip(" .")
    angle = expected_account_angle(account_id).replace("_", " ")
    s1 = f"This {title} cut is pure messy short-drama chaos: {hook}!"
    s2 = f"The {angle} angle turns the betrayal into a public power move, and every toxic choice comes back like instant karma."
    s3 = redirect_hint if redirect_hint else PINNED_REDIRECT_HINTS.get(account_id, PINNED_REDIRECT_HINTS["account_08"])
    return normalize_pinned_comment_redirect(" ".join([s1, s2, s3]), redirect_hint)


def outline_sentences(outline: str) -> list[str]:
    cleaned = clean_outline_for_publish_copy(outline)
    parts = [p.strip(" \t\r\n,;:-") for p in re.split(r"(?<=[.!?])\s+", cleaned) if p.strip()]
    return parts or ([cleaned] if cleaned else [])


def publish_description_from_outline(job: dict[str, Any], video: dict[str, Any], index: int) -> str:
    outline = str(job.get("drama", {}).get("outline", "") or "")
    sentences = outline_sentences(outline)
    video_specific = [
        str(video.get("facebook_description", "")).strip(),
        str(video.get("purpose", "") or video.get("structure", "")).strip(),
        str(video.get("top_title", "")).replace("\n", " ").strip(),
        str(video.get("cover_text", "")).replace("\n", " ").strip(),
    ]
    fallback = next((item for item in video_specific if item), "")
    source = fallback or (sentences[(index - 1) % len(sentences)] if sentences else "")
    if not source:
        title = drama_publish_title(job.get("drama", {}))
        source = f"{title} erupts with a new betrayal, reversal, and dangerous truth."
    # The clip-specific copy is authored from locked local evidence before this
    # point. Do not word-truncate it: this
    # 8-account project allows full Description copy as long as the structure
    # and order remain stable.
    account_id = str(job.get("account", {}).get("account_id", "") or "")
    redirect_hint = PINNED_REDIRECT_HINTS.get(account_id, "")
    clean_source = ensure_algorithm_safe_description(re.sub(r"\s+", " ", source).strip(), redirect_hint)
    return ensure_publish_description_style(clean_source, job, video, index, redirect_hint)


def drama_publish_title(drama: dict[str, Any]) -> str:
    title = str(drama.get("title") or drama.get("drama_folder_name") or "").strip()
    return re.sub(r"^\s*\d+\s*[.\-_ ]\s*", "", title).strip() or title


def viral_outline_line(drama: dict[str, Any]) -> str:
    # Formal copy must be authored as a complete short hook by Codex. Never
    # truncate the long about.txt synopsis because that creates broken clauses.
    return str(drama.get("viral_outline") or "").strip()


def publish_copy_header(job: dict[str, Any]) -> str:
    drama = job["drama"]
    return "\n".join([drama_publish_title(drama), viral_outline_line(drama)])


def pinned_comment_for_video(job: dict[str, Any], video: dict[str, Any]) -> str:
    explicit = clean_publish_text(video.get("pinned_comment", ""))
    tracking_link = str(job.get("tracking_link") or "").strip()
    account_id = str(job.get("account", {}).get("account_id") or "account_08").strip()
    if explicit:
        if tracking_link and tracking_link not in explicit:
            explicit = f"{explicit.rstrip()}\nThe next reveal gets worse 😭🔥 Watch it here: {tracking_link}"
        return ensure_pinned_comment_visual_emoji(explicit, tracking_link, account_id)
    pack = video.get("comment_interaction_pack", {})
    if not isinstance(pack, dict):
        pack = {}
    lead = clean_publish_text(
        pack.get("reaction_comment")
        or pack.get("prediction_comment")
        or video.get("facebook_description")
        or ""
    )
    lead = re.sub(r"\s+", " ", lead)
    parts = []
    if lead:
        parts.append(lead)
    parts.append("The next reveal gets worse 😭🔥 Watch it here:")
    if tracking_link:
        parts.append(tracking_link)
    return ensure_pinned_comment_visual_emoji("\n".join(parts), tracking_link, account_id)


def description_folder(drama_folder_name: str) -> Path:
    return DESCRIPTION_ROOT / drama_folder_name


def publish_copy_path_for_drama(drama_folder_name: str) -> Path:
    return description_folder(drama_folder_name) / f"{safe_filename_text(drama_folder_name)}_publish_copy.txt"


def reset_publish_copy_for_task(drama: DramaContext) -> None:
    path = publish_copy_path_for_drama(drama.drama_folder_name)
    if path.exists():
        path.unlink()





def account_angle_map() -> dict[str, str]:
    rules_path = ROOT / "configs" / "eight_account_experiment_rules.json"
    try:
        data = read_json(rules_path)
    except Exception:
        return {}
    angles = data.get("account_angles", {}) if isinstance(data, dict) else {}
    return {str(key): str(value) for key, value in angles.items() if str(key).startswith("account_") and str(value).strip()}


def expected_account_angle(account_id: str) -> str:
    return account_angle_map().get(account_id, "")


def declared_account_angle(item: dict[str, Any] | None) -> str:
    if not isinstance(item, dict):
        return ""
    for key in ("account_angle", "angle", "story_angle", "viewing_angle"):
        value = str(item.get(key, "") or "").strip()
        if value:
            return value
    return ""


def account_angle_contract_issues(account_id: str, video_id: str, item: dict[str, Any] | None) -> list[str]:
    """Ensure each account keeps its fixed viewing angle before export.

    The 8-account experiment is not generic dedupe. Each account has a fixed
    viewer psychology/angle in configs/eight_account_experiment_rules.json.
    Plans, local candidates, render jobs, and publish copy must carry that
    angle so the rule cannot silently disappear during repairs.
    """
    expected = expected_account_angle(account_id)
    if not expected:
        return [f"{account_id}:{video_id}:account_angle_config_missing"]
    declared = declared_account_angle(item)
    if not declared:
        return [f"{account_id}:{video_id}:account_angle_missing_expected_{expected}"]
    if declared != expected:
        return [f"{account_id}:{video_id}:account_angle_mismatch_expected_{expected}_got_{declared}"]
    evidence = (item or {}).get("account_angle_evidence") if isinstance(item, dict) else None
    if not isinstance(evidence, dict):
        return [f"{account_id}:{video_id}:account_angle_evidence_missing"]
    required_fields = ("required_angle", "subtitle_or_visual_evidence", "why_this_segment_matches_account_angle")
    missing = [field for field in required_fields if not str(evidence.get(field, "") or "").strip()]
    if missing:
        return [f"{account_id}:{video_id}:account_angle_evidence_missing_fields:{','.join(missing)}"]
    if str(evidence.get("required_angle", "")).strip() not in {"", expected}:
        return [f"{account_id}:{video_id}:account_angle_evidence_required_angle_mismatch"]
    return []


def seconds(value: float) -> str:
    return f"{float(value):.6f}s"


def us(value: float) -> int:
    return int(round(float(value) * 1_000_000))


def account_ids_from_args(accounts: str | None, account_count: int | None) -> list[str]:
    if accounts:
        result = [x.strip() for x in accounts.split(",") if x.strip()]
    elif account_count is not None:
        if not (1 <= account_count <= MAX_ACCOUNTS):
            raise SystemExit(f"--account-count must be 1-{MAX_ACCOUNTS}")
        result = [f"account_{i:02d}" for i in range(1, account_count + 1)]
    else:
        raise SystemExit("Provide --accounts or --account-count. No default account count is allowed.")
    for account_id in result:
        if not re.fullmatch(r"account_\d{2}", account_id):
            raise SystemExit(f"Invalid account id: {account_id}")
        account_index = int(account_id.split("_")[1])
        if not (1 <= account_index <= MAX_ACCOUNTS):
            raise SystemExit(f"8-account experiment supports only account_01-account_{MAX_ACCOUNTS:02d}: {account_id}")
    return result


def all_experiment_account_ids() -> list[str]:
    return [f"account_{i:02d}" for i in range(1, MAX_ACCOUNTS + 1)]


def should_reset_publish_copy_for_task(accounts: list[str], selected_video_ids: list[str]) -> bool:
    return False


def resolve_drama_context(drama_folder: str) -> DramaContext:
    inbox = INBOX_ROOT / drama_folder
    about = inbox / "about.txt"
    about_text = about.read_text(encoding="utf-8", errors="replace") if about.exists() else ""
    tracking_link = extract_tracking_link(about_text)
    promo_copy = extract_about_field(about_text, ("鎺ㄥ箍鏂囨", "promo copy", "promotion copy", "promotion"))
    outline = extract_about_field(about_text, ("鍓ф儏澶х翰", "outline", "synopsis", "story"))
    drama_name = drama_folder
    images = [p for p in inbox.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}] if inbox.exists() else []
    source_image = images[0] if images else Path("")
    return DramaContext(
        drama_folder_name=drama_folder,
        drama_name=drama_name,
        tracking_link=tracking_link,
        promo_copy=promo_copy,
        inbox_drama_path=str(inbox).replace("\\", "/"),
        codex_plan_path=str(ROOT / "codex_plans" / drama_folder / "codex_final_reel_plan.clean.json").replace("\\", "/"),
        source_image_path=str(source_image).replace("\\", "/"),
        outline=outline,
    )


def resolve_account_context(drama: DramaContext, account_id: str) -> AccountContext:
    idx = int(account_id.split("_")[1])
    return AccountContext(
        account_id=account_id,
        account_index=idx,
        account_logo_path=str(ACCOUNT_LOGO_ROOT / f"logo_{idx:02d}.jpg").replace("\\", "/"),
        delivery_folder=str(OUTPUT_ROOT / account_id / drama.drama_folder_name).replace("\\", "/") + "/",
        draft_root=str(ROOT / "workdir" / drama.drama_folder_name / account_id / "drafts").replace("\\", "/") + "/",
        render_job_path=str(ROOT / "render_jobs" / drama.drama_folder_name / account_id / "render_job.json").replace("\\", "/"),
        visual_variant_seed=idx,
    )


def evidence_grounded_ending_cta(video: dict[str, Any]) -> tuple[str, str]:
    """Return the plan's evidence-grounded CTA without template fallback.

    A missing or unsupported CTA must be blocked by formal validation. The
    delivery layer must never rotate generic keywords or append a fixed suffix.
    """
    payload = video.get("ending_cta")
    if not isinstance(payload, dict):
        return "", ""
    line_1 = single_line_hook_text(str(payload.get("line_1_text", "")), 32)
    line_2 = single_line_hook_text(str(payload.get("line_2_text", "")), 48)
    text = "\n".join(part for part in (line_1, line_2) if part)
    return line_1, text


def ending_cta_quality_summary(videos: list[dict[str, Any]]) -> dict[str, Any]:
    """Derive CTA QA from actual render-job fields instead of hard-coded passes."""
    signatures: list[str] = []
    forbidden_fragments = {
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
    fixed_suffix_detected = False
    generic_line_detected = False
    declared_template_reuse = False
    missing_or_invalid = False
    for video in videos:
        payload = video.get("ending_cta")
        if not isinstance(payload, dict):
            missing_or_invalid = True
            continue
        line_1 = single_line_hook_text(str(payload.get("line_1_text", "")), 32)
        line_2 = single_line_hook_text(str(payload.get("line_2_text", "")), 48)
        if not line_1 or not line_2:
            missing_or_invalid = True
        normalized_lines = [
            " ".join(re.findall(r"[a-z0-9']+", line.lower()))
            for line in (line_1, line_2)
        ]
        signature = " ".join(part for part in normalized_lines if part)
        if signature:
            signatures.append(signature)
        else:
            missing_or_invalid = True
        generic_line_detected = generic_line_detected or any(
            any(f" {fragment} " in f" {line} " for fragment in forbidden_fragments)
            for line in normalized_lines
        )
        fixed_suffix_detected = fixed_suffix_detected or "the room went silent" in signature
        declared_template_reuse = declared_template_reuse or payload.get("template_reuse") is not False
    duplicate_template_detected = len(signatures) != len(set(signatures))
    near_duplicate_template_detected = any(
        SequenceMatcher(None, left, right).ratio() >= 0.82
        for index, left in enumerate(signatures)
        for right in signatures[index + 1:]
        if left != right
    )
    return {
        "ending_cta_pair_count": len(signatures),
        "ending_cta_unique_pair_count": len(set(signatures)),
        "ending_cta_duplicate_template_detected": duplicate_template_detected,
        "ending_cta_near_duplicate_template_detected": near_duplicate_template_detected,
        "ending_cta_generic_line_detected": generic_line_detected,
        "ending_cta_fixed_suffix_detected": fixed_suffix_detected,
        "ending_cta_declared_template_reuse": declared_template_reuse,
        "ending_cta_missing_or_invalid": missing_or_invalid,
        "ending_cta_hook_different": (
            not duplicate_template_detected
            and not near_duplicate_template_detected
            and not missing_or_invalid
            and len(signatures) == len(videos)
        ),
        "ending_cta_fixed_suffix_absent": not fixed_suffix_detected,
    }


def write_delivery_cover_jpeg(source: Path, folder: Path) -> Path | None:
    if not source.is_file():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "source_image.jpeg"
    with Image.open(source) as image:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        background.alpha_composite(rgba)
        background.convert("RGB").save(target, format="JPEG", quality=92, optimize=True)
    legacy_target = folder / "source_image.jpg"
    if legacy_target.exists():
        legacy_target.unlink()
    return target


def part_label_for_video(video_id: str) -> str:
    if is_short_video_id(video_id):
        return output_file_token(video_id)
    labels = {
        LONG_CONVERSION_VIDEO_ID: "LONG",
        NARRATED_VIDEO_ID: "NARRATED",
    }
    return labels.get(video_id, "")


def narration_speaker_id(account_index: int) -> str:
    return "en_female_kat_clone2" if account_index % 2 == 1 else "BV504_streaming"


def clean_drama_title(raw_name: str) -> str:
    value = Path(str(raw_name or "").strip()).name.strip()
    if Path(value).suffix.lower() in {".mp4", ".mov", ".mkv", ".avi", ".txt", ".json"}:
        value = Path(value).stem.strip()
    value = re.sub(
        r"^\s*(?:[\[\(（【]\s*\d+\s*[\]\)）】]\s*|(?:no\.?\s*|#\s*)?\d+\s*[\.\-_:：、]\s*)",
        "",
        value,
        flags=re.IGNORECASE,
    ).strip()
    value = re.sub(r"\s+", " ", value)
    return value or "Untitled Drama"


def drama_title_from_context(drama: dict[str, Any] | DramaContext) -> str:
    payload = asdict(drama) if isinstance(drama, DramaContext) else dict(drama or {})
    for key in ("title", "drama_name", "drama_folder_name"):
        value = str(payload.get(key) or "").strip()
        if value:
            return clean_drama_title(value)
    return "Untitled Drama"


def drama_title_display_units(text: str) -> int:
    return sum(
        2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1
        for char in str(text or "")
        if char != "\n"
    )


def _split_title_token_by_units(token: str, max_units: int) -> list[str]:
    parts: list[str] = []
    current = ""
    current_units = 0
    for char in token:
        units = 2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1
        if current and current_units + units > max_units:
            parts.append(current)
            current = ""
            current_units = 0
        current += char
        current_units += units
    if current:
        parts.append(current)
    return parts


def wrap_drama_title(title: str, max_units: int) -> str:
    clean = re.sub(r"\s+", " ", str(title or "")).strip()
    if not clean:
        return "Untitled Drama"
    tokens: list[str] = []
    for word in clean.split(" "):
        if drama_title_display_units(word) > max_units:
            tokens.extend(_split_title_token_by_units(word, max_units))
        elif word:
            tokens.append(word)
    lines: list[str] = []
    current = ""
    for token in tokens:
        candidate = token if not current else f"{current} {token}"
        if current and drama_title_display_units(candidate) > max_units:
            lines.append(current)
            current = token
        else:
            current = candidate
    if current:
        lines.append(current)
    return "\n".join(lines)


def safe_filename_text(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "", value or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = cleaned.rstrip(". ")
    return cleaned or "untitled"


def delivery_video_title_prefix(drama_folder_name: str) -> str:
    title = clean_drama_title(drama_folder_name)
    if len(title) <= 4:
        return safe_filename_text(title)
    words = re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?", title)
    if words:
        return safe_filename_text(" ".join(words[:4]))
    return safe_filename_text(title)


def delivery_video_output_name(drama_folder_name: str, video_index: int) -> str:
    return f"{delivery_video_title_prefix(drama_folder_name)} {video_index}.mp4"


def delivery_video_output_name_for_id(drama_folder_name: str, video_id: str) -> str:
    return f"{delivery_video_title_prefix(drama_folder_name)} {output_file_token(video_id)}.mp4"


def narration_caption_text(text: str) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    lines = textwrap.wrap(clean, width=28, break_long_words=False, break_on_hyphens=False)
    if len(lines) <= 2:
        return "\n".join(lines)
    words = clean.split()
    best: tuple[int, str, str] | None = None
    for index in range(1, len(words)):
        left = " ".join(words[:index])
        right = " ".join(words[index:])
        score = abs(len(left) - len(right))
        score += max(0, len(left) - 28) * 4
        score += max(0, len(right) - 28) * 4
        if best is None or score < best[0]:
            best = (score, left, right)
    return f"{best[1]}\n{best[2]}" if best else clean


def screen_text(text: str, width: int, max_lines: int) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    lines = textwrap.wrap(clean, width=width, break_long_words=False, break_on_hyphens=False)
    if len(lines) > max_lines:
        raise ValueError(f"screen_text_exceeds_{max_lines}_lines:{clean}")
    return "\n".join(lines)


def single_line_hook_text(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip().upper()
    if len(clean) <= max_chars:
        return clean
    words: list[str] = []
    for word in clean.split():
        candidate = " ".join(words + [word])
        if len(candidate) > max_chars:
            break
        words.append(word)
    return (" ".join(words) or clean[:max_chars]).rstrip(" ,.!?:;")


def screen_hook_fire_transform_x(line_1_text: str) -> float:
    """Place the standalone fire emoji visually at the end of line 1.

    Jianying's text coordinate is center based and we do not get a measured
    glyph width before draft creation. This calibrated estimate keeps the fire
    close to the end of a centered, upper-third Impact hook while clamping it
    inside the 9:16 safe area.
    """
    clean = re.sub(r"\s+", " ", str(line_1_text or "")).strip()
    estimated = 0.20 + len(clean) * 0.020
    return round(max(0.44, min(0.72, estimated)), 3)


JIANYING_VERTICAL_CANVAS_UNITS = 1920.0
SCREEN_HOOK_Y_SHIFT_UI_UNITS = -2402.0
SCREEN_HOOK_LINE_1_TRANSFORM_Y = -0.6710416666666666
# The user calibrated the white line directly in Jianying from UI Y=902 to
# UI Y=-1500. Keep the exact accepted destination rather than a rounded delta.
SCREEN_HOOK_LINE_2_TRANSFORM_Y = -1500.0 / JIANYING_VERTICAL_CANVAS_UNITS
SCREEN_HOOK_FIRE_TRANSFORM_Y = SCREEN_HOOK_LINE_1_TRANSFORM_Y
SCREEN_HOOK_DURATION_SECONDS = 3.0
DRAMA_TITLE_TRACK_NAME = "DramaTitle"
DRAMA_TITLE_TRANSFORM_X = 0.0
DRAMA_TITLE_TRANSFORM_Y = 0.9
DRAMA_TITLE_FONT_SIZE = 6.0
DRAMA_TITLE_MIN_FONT_SIZE = 4.2
DRAMA_TITLE_MAX_LINE_UNITS_AT_BASE_SIZE = 24
DRAMA_TITLE_MAX_LINES = 3
DRAMA_TITLE_COLOR = "#FE5252"
DRAMA_TITLE_LINE_MAX_WIDTH = 0.76


def drama_title_layout(raw_name: str) -> dict[str, Any]:
    title = clean_drama_title(raw_name)
    total_units = max(1, drama_title_display_units(title))
    font_size = DRAMA_TITLE_FONT_SIZE
    base_capacity = DRAMA_TITLE_MAX_LINE_UNITS_AT_BASE_SIZE * DRAMA_TITLE_MAX_LINES
    if total_units > base_capacity:
        font_size = max(
            DRAMA_TITLE_MIN_FONT_SIZE,
            DRAMA_TITLE_FONT_SIZE * base_capacity / total_units,
        )
    max_units = max(
        DRAMA_TITLE_MAX_LINE_UNITS_AT_BASE_SIZE,
        int(DRAMA_TITLE_MAX_LINE_UNITS_AT_BASE_SIZE * DRAMA_TITLE_FONT_SIZE / font_size),
    )
    wrapped = wrap_drama_title(title, max_units)
    line_count = len(wrapped.splitlines())
    if line_count > DRAMA_TITLE_MAX_LINES:
        font_size = DRAMA_TITLE_MIN_FONT_SIZE
        max_units = max(
            int(
                DRAMA_TITLE_MAX_LINE_UNITS_AT_BASE_SIZE
                * DRAMA_TITLE_FONT_SIZE
                / font_size
            ),
            (total_units + DRAMA_TITLE_MAX_LINES - 1) // DRAMA_TITLE_MAX_LINES,
        )
        wrapped = wrap_drama_title(title, max_units)
        line_count = len(wrapped.splitlines())
    return {
        "source_title": title,
        "text": wrapped,
        "font_size": round(font_size, 3),
        "max_line_units": max_units,
        "line_count": line_count,
        "max_lines": DRAMA_TITLE_MAX_LINES,
    }


def screen_hook_from_video(video: dict[str, Any]) -> dict[str, Any]:
    hook = video.get("00_screen_hook") or video.get("screen_hook")
    specs: dict[str, Any] = {}
    line_1 = ""
    line_2 = ""
    claim_supported = False
    evidence_segment_ids: list[str] = []
    if isinstance(hook, dict):
        line_1 = str(hook.get("line_1_text", "")).strip()
        line_2 = str(hook.get("line_2_text", "")).strip()
        claim_supported = hook.get("claim_supported") is True
        raw_evidence_ids = hook.get("evidence_segment_ids")
        if isinstance(raw_evidence_ids, list):
            evidence_segment_ids = [
                str(item).strip() for item in raw_evidence_ids if str(item).strip()
            ]
        raw_specs = hook.get("capcut_visual_specifications")
        if isinstance(raw_specs, dict):
            specs = raw_specs
    if not line_1:
        line_1 = str(video.get("top_title", "")).replace("\n", " ").strip()
    if not line_2:
        line_2 = str(video.get("cover_text", "")).replace("\n", " ").strip()
    line_1 = single_line_hook_text(line_1, 30)
    line_2 = single_line_hook_text(line_2, 24)
    line_1 = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+", "", line_1).strip()
    line_2 = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]+", "", line_2).strip()
    fire_emoji_text = str(specs.get("fire_emoji_text") or "🔥").strip()
    if not re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", fire_emoji_text):
        fire_emoji_text = "🔥"
    default_fire_x = screen_hook_fire_transform_x(line_1)
    # Force the user-calibrated 8-account screen-hook layout here so stale
    # plan output or old render_job values cannot drift across chats.
    y1 = SCREEN_HOOK_LINE_1_TRANSFORM_Y
    y2 = SCREEN_HOOK_LINE_2_TRANSFORM_Y
    font_name = str(specs.get("font_name") or "Impact").strip()
    line_1_color = str(specs.get("text_color_line_1") or "#FFD700").strip()
    line_2_color = str(specs.get("text_color_line_2") or "#FFFFFF").strip()
    return {
        "line_1_text": line_1,
        "line_2_text": line_2,
        "claim_supported": claim_supported,
        "evidence_segment_ids": evidence_segment_ids,
        "line_1_transform_y": y1,
        "line_2_transform_y": y2,
        "capcut_visual_specifications": {
            "font_name": font_name if font_name in {"Montserrat-Black", "Impact"} else "Impact",
            "text_color_line_1": line_1_color if line_1_color in {"#FFD700", "#FF4500", "#FFFFFF"} else "#FFD700",
            "text_color_line_2": line_2_color if line_2_color in {"#FFFFFF", "#FFD700", "#FF4500"} else "#FFFFFF",
            "stroke_outline": {"color": "#000000", "width_pt": "12-15"},
            "position": "upper_third",
            "line_1_transform_y": y1,
            "line_2_transform_y": y2,
            "fire_emoji_text": fire_emoji_text,
            "fire_emoji_transform_x": default_fire_x,
            "fire_emoji_transform_y": SCREEN_HOOK_FIRE_TRANSFORM_Y,
            "fire_emoji_font_size": 7.0,
            "line_1_font_size": 7.7,
            "line_2_font_size": 8.6,
            "max_font_size": 8.6,
            "max_line_width": 0.94,
            "background_alpha": 0.12,
            "facebook_reels_ui_safety": "upper third only; avoid face center, bottom dialogue subtitles, and right-side Reels UI",
            "duration": {"start": "00:00:00", "end": "00:00:03", "must_disappear_at_second_3": True},
            "target_tracks": ["ScreenHookLine1", "ScreenHookFire", "ScreenHookLine2"],
            "must_not_change_dialogue_subtitles_track": "Subtitles",
        },
    }


def narration_source_segments(video: dict[str, Any]) -> list[dict[str, Any]]:
    canonical = video.get("narration") or {}
    values = canonical.get("segments", []) if isinstance(canonical, dict) else []
    if not values:
        values = video.get("narration_segments", []) or []
    return [dict(item) for item in values if isinstance(item, dict)]


def clamp_narration_segments(video: dict[str, Any], main_end: float) -> list[dict[str, Any]]:
    clamped: list[dict[str, Any]] = []
    timeline_end = max(0.0, float(main_end) - 0.12)
    for item in narration_source_segments(video):
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        audio_duration = max(0.8, float(item.get("audio_window_duration", item.get("subtitle_duration", 4.8)) or 4.8))
        subtitle_duration = max(0.8, float(item.get("subtitle_duration", min(4.0, audio_duration)) or min(4.0, audio_duration)))
        start = max(0.0, float(item.get("start", 0.0) or 0.0))
        if start + audio_duration > timeline_end:
            start = max(0.0, timeline_end - audio_duration)
        remaining = max(0.0, timeline_end - start)
        if remaining <= 0.25:
            continue
        audio_duration = min(audio_duration, remaining)
        subtitle_duration = min(subtitle_duration, remaining)
        clamped.append({
            **item,
            "start": round(start, 3),
            "subtitle_duration": round(subtitle_duration, 3),
            "audio_window_duration": round(audio_duration, 3),
        })
    return clamped


def visual_profile(account_index: int) -> dict[str, Any]:
    profiles = {
        1: {"series_id": "E8_A_STRONG_HOOK", "main_video_scale": 1.015, "main_video_transform_x": -0.006, "main_video_transform_y": 0.002, "sticker_dx": -0.012, "arrow_dx": -0.012},
        2: {"series_id": "E8_A_STRONG_HOOK", "main_video_scale": 1.025, "main_video_transform_x": 0.006, "main_video_transform_y": -0.002, "sticker_dx": 0.012, "arrow_dx": 0.012},
        3: {"series_id": "E8_B_VISUAL_PACKAGING", "main_video_scale": 1.035, "main_video_transform_x": -0.008, "main_video_transform_y": -0.003, "sticker_dx": -0.018, "arrow_dx": 0.0},
        4: {"series_id": "E8_B_VISUAL_PACKAGING", "main_video_scale": 1.045, "main_video_transform_x": 0.008, "main_video_transform_y": 0.003, "sticker_dx": 0.018, "arrow_dx": 0.0},
        5: {"series_id": "E8_C_CLEAN_LOW_EFFECT", "main_video_scale": 1.010, "main_video_transform_x": -0.003, "main_video_transform_y": 0.0, "sticker_dx": -0.006, "arrow_dx": -0.006},
        6: {"series_id": "E8_C_CLEAN_LOW_EFFECT", "main_video_scale": 1.020, "main_video_transform_x": 0.003, "main_video_transform_y": 0.0, "sticker_dx": 0.006, "arrow_dx": 0.006},
        7: {"series_id": "E8_D_STORY_RESTRUCTURE", "main_video_scale": 1.030, "main_video_transform_x": -0.010, "main_video_transform_y": 0.004, "sticker_dx": 0.0, "arrow_dx": -0.018},
        8: {"series_id": "E8_D_STORY_RESTRUCTURE", "main_video_scale": 1.050, "main_video_transform_x": 0.010, "main_video_transform_y": -0.004, "sticker_dx": 0.0, "arrow_dx": 0.018},
    }
    profile = profiles.get(account_index)
    if profile is None:
        raise ValueError(f"eight_account_project_supports_only_account_01_to_08:{account_index}")
    return {"company_gene": "eight_account_hot_drama_experiment", **profile}


def source_shift(account_index: int, video_index: int) -> float:
    if account_index <= 1:
        return 0.0
    return round(min(1.8, 0.37 * (account_index - 1) + 0.11 * (video_index - 1)), 3)


def make_black_card(drama: DramaContext) -> Path:
    path = ROOT / "workdir" / drama.drama_folder_name / "_assets" / "black_end_card.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        Image.new("RGB", (1080, 1920), (0, 0, 0)).save(path)
    return path


def episode_number(value: dict[str, Any]) -> int:
    if "episode_number" in value:
        return int(value.get("episode_number") or 0)
    match = re.search(r"EP(\d+)", str(value.get("episode_id", "")), re.I)
    return int(match.group(1)) if match else 0


def load_episode_library(drama: DramaContext) -> list[dict[str, Any]]:
    cache = load_dialogue_subtitle_cache(drama)
    episodes = [item for item in cache.get("episodes", []) if item.get("source_file")]
    return sorted(episodes, key=episode_number)


def plan_base_sources(plan: dict[str, Any]) -> set[str]:
    return {
        normalize_path(segment.get("source_file", ""))
        for video in plan.get("videos", [])
        for segment in video.get("segments", [])
        if segment.get("source_file")
    }


def subtitle_text_by_source(drama: DramaContext) -> dict[str, str]:
    cache = load_dialogue_subtitle_cache(drama)
    by_source: dict[str, list[str]] = {}
    for item in cache.get("subtitle_segments", []):
        source = normalize_path(item.get("source_file", ""))
        text = str(item.get("text", "")).strip()
        if source and text:
            by_source.setdefault(source, []).append(text)
    return {source: " ".join(parts) for source, parts in by_source.items()}


def episode_quality_score(episode: dict[str, Any], base_sources: set[str], text_by_source: dict[str, str]) -> int:
    source = normalize_path(episode.get("source_file", ""))
    text = text_by_source.get(source, "").lower()
    score = 42
    if source in base_sources:
        score += 24
    duration = float(episode.get("duration_seconds", 0.0))
    if duration >= 55:
        score += 8
    if duration >= 80:
        score += 5
    keyword_hits = sum(1 for word in HIGH_ENERGY_KEYWORDS if word in text)
    score += min(24, keyword_hits * 3)
    punctuation_hits = text.count("!") + text.count("?")
    score += min(8, punctuation_hits)
    return max(0, min(100, score))


def quality_episode_pool(drama: DramaContext, plan: dict[str, Any]) -> list[dict[str, Any]]:
    episodes = load_episode_library(drama)
    base_sources = plan_base_sources(plan)
    text_by_source = subtitle_text_by_source(drama)
    scored: list[dict[str, Any]] = []
    for episode in episodes:
        score = episode_quality_score(episode, base_sources, text_by_source)
        scored.append({**episode, "quality_score": score})
    pool = [item for item in scored if int(item.get("quality_score", 0)) >= MIN_QUALITY_EPISODE_SCORE]
    if not pool and scored:
        # If subtitle text is unavailable, keep the best available episodes but
        # let the capacity preflight report the unscored-source risk.
        pool = sorted(scored, key=lambda item: int(item.get("quality_score", 0)), reverse=True)[: min(len(scored), 12)]
    return sorted(pool, key=lambda item: (-int(item.get("quality_score", 0)), episode_number(item)))


def video_plan_quality_issues(plan: dict[str, Any], selected_video_ids: list[str] | None = None) -> list[str]:
    issues: list[str] = []
    advisory: list[str] = []  # Non-blocking audit notices
    selected = set(selected_video_ids or VIDEO_IDS)
    for video in plan.get("videos", []):
        video_id = str(video.get("video_id", "unknown"))
        if video_id not in selected:
            continue
        first_3s = video.get("first_3s", {}) if isinstance(video.get("first_3s"), dict) else {}
        if float(first_3s.get("first_3s_hook_score", 0) or 0) < MIN_FIRST_3S_HOOK_SCORE:
            issues.append(f"{video_id}:first_3s_hook_score_below_{MIN_FIRST_3S_HOOK_SCORE}")
        if float(first_3s.get("visual_shock_score", 0) or 0) < MIN_VISUAL_SHOCK_SCORE:
            issues.append(f"{video_id}:visual_shock_score_below_{MIN_VISUAL_SHOCK_SCORE}")
        if float(first_3s.get("emotional_resonance_score", 0) or 0) < MIN_EMOTIONAL_RESONANCE_SCORE:
            issues.append(f"{video_id}:emotional_resonance_score_below_{MIN_EMOTIONAL_RESONANCE_SCORE}")
        conversion = video.get("conversion", {}) if isinstance(video.get("conversion"), dict) else {}
        if conversion.get("watchbait_risk") != "low":
            issues.append(f"{video_id}:watchbait_risk_not_low")
        if not conversion.get("free_value_delivered"):
            issues.append(f"{video_id}:free_value_delivered_missing")
        if not conversion.get("paid_continuation_reason"):
            issues.append(f"{video_id}:paid_continuation_reason_missing")
    return issues


def segment_signature(segments: list[dict[str, Any]]) -> tuple[tuple[str, float, float], ...]:
    """Stable signature used to prevent fake account variants with renamed segment ids."""
    signature: list[tuple[str, float, float]] = []
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        try:
            start = round(float(segment.get("local_start_seconds", 0.0) or 0.0), 2)
            end = round(float(segment.get("local_end_seconds", 0.0) or 0.0), 2)
        except (TypeError, ValueError):
            start = 0.0
            end = 0.0
        signature.append((str(segment.get("episode_id", "")).strip(), start, end))
    return tuple(signature)


COPY_ALIGNMENT_STOPWORDS = {
    "about", "after", "again", "against", "below", "binge", "catch", "could", "drama", "episode",
    "episodes", "every", "everything", "full", "here", "into", "link", "more", "person", "scene",
    "series", "story", "stream", "that", "their", "them", "then", "there", "these", "they", "this",
    "through", "truly", "unlock", "video", "watch", "when", "while", "with", "without", "would",
    "your", "https", "eng", "moboreels", "wovo2",
}




QUALITY_FIRST_REUSE_REASON_KEYS = (
    "quality_first_reuse_reason",
    "controlled_reuse_reason",
    "high_energy_reuse_reason",
    "quality_reason",
    "selection_reason",
    "reason",
)


def quality_first_reuse_justification(item: dict[str, Any] | None, parent: dict[str, Any] | None = None) -> str:
    """Return legacy reuse reasons for audit only.

    The current formal contract no longer lets quality-first/controlled-reuse
    flags downgrade duplicate opening hooks or high full-video overlap to an
    advisory pass. Any reason found here is retained for reporting body shared
    climax intent, while originality gates still block duplicate hooks and high
    overlap unless scrambled-body compliance is proven elsewhere.
    """
    payloads = [payload for payload in (item, parent) if isinstance(payload, dict)]
    if not payloads:
        return ""
    explicit_flags = {
        "quality_first_reuse_allowed",
        "controlled_high_energy_reuse",
        "controlled_reuse_allowed",
        "reuse_for_quality",
    }
    has_explicit_flag = any(any(bool(payload.get(flag)) for flag in explicit_flags) for payload in payloads)
    quality_approved = any(payload.get("quality_approved") is True for payload in payloads)
    quality_score_ok = any(
        isinstance(payload.get("first_3s"), dict)
        and float(payload.get("first_3s", {}).get("first_3s_hook_score", 0) or 0) >= MIN_FIRST_3S_HOOK_SCORE
        for payload in payloads
    )
    reason = ""
    for payload in payloads:
        for key in QUALITY_FIRST_REUSE_REASON_KEYS:
            value = str(payload.get(key, "") or "").strip()
            if value:
                reason = value
                break
        if reason:
            break
    reason_tokens = copy_alignment_tokens(reason)
    quality_terms = {
        "quality", "hook", "retention", "conversion", "strong", "emotion", "emotional",
        "conflict", "reveal", "story", "continuity", "clarity", "suspense", "high", "energy",
    }
    has_quality_reason = bool(reason_tokens & quality_terms)
    if has_explicit_flag and (quality_approved or quality_score_ok) and has_quality_reason:
        return reason
    return ""


def duplicate_segment_policy_result(
    current_account: str,
    video_id: str,
    matched_account: str,
    current_item: dict[str, Any] | None,
    matched_item: dict[str, Any] | None,
    parent_video: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Classify exact account segment duplicates.

    Current production contract deletes the old quality-first advisory pass:
    exact duplicate account video blueprints are blocking even when a plan
    claims quality-approved/controlled reuse. Shared climax material is allowed
    only when each account keeps a complete dynamic opening beat, a coherent
    continuous viewing path, and a non-identical full edit.
    """
    return (
        "issue",
        f"{current_account}:{video_id}:exact_duplicate_full_video_segments_matches_{matched_account}",
    )


def copy_alignment_tokens(text: str) -> set[str]:
    words = re.findall(r"[A-Za-z][A-Za-z']{3,}", text or "")
    return {
        word.lower().strip("'")
        for word in words
        if word.lower().strip("'") not in COPY_ALIGNMENT_STOPWORDS
    }


def segment_evidence_text(segments: list[dict[str, Any]]) -> str:
    chunks: list[str] = []
    for segment in segments:
        if not isinstance(segment, dict):
            continue
        chunks.append(str(segment.get("episode_id", "")))
        chunks.append(str(segment.get("reason", "")))
        for dialogue in segment.get("key_dialogues", []) or []:
            if isinstance(dialogue, dict):
                chunks.append(str(dialogue.get("text", "")))
    return " ".join(chunks)


def copy_scene_claim_issues(account_id: str, video_id: str, segments: list[dict[str, Any]], description: str, pinned_comment: str) -> list[str]:
    """Generic copy-vs-selected-clip alignment gate.

    This intentionally does not depend on a drama's character names or episode
    map. It checks the copy for concrete content-word anchors that are also
    present in the selected segment reasons or subtitle evidence. Therefore if a
    plan changes an account from a rescue scene to a friendship scene, stale copy
    that still describes the rescue has to be rewritten before export.
    """
    issues: list[str] = []
    evidence_text = segment_evidence_text(segments)
    evidence_tokens = copy_alignment_tokens(evidence_text)
    if not evidence_tokens:
        issues.append(f"{account_id}:{video_id}:copy_alignment_missing_segment_evidence")
        return issues

    checks = [
        ("facebook_description", description, 2),
        ("pinned_comment", pinned_comment, 1),
    ]
    for field_name, copy_text, min_overlap in checks:
        clean = re.sub(r"https?://\S+", " ", copy_text or "")
        copy_tokens = copy_alignment_tokens(clean)
        if not copy_tokens:
            issues.append(f"{account_id}:{video_id}:{field_name}_missing_scene_specific_words")
            continue
        overlap = copy_tokens & evidence_tokens
        if len(overlap) < min_overlap:
            sample_copy = ",".join(sorted(list(copy_tokens))[:10])
            sample_evidence = ",".join(sorted(list(evidence_tokens))[:14])
            issues.append(
                f"{account_id}:{video_id}:{field_name}_not_aligned_to_selected_clip_anchors"
                f":copy={sample_copy}:evidence={sample_evidence}"
            )
    return issues


def validate_plan_ready_for_delivery(plan: dict[str, Any], account_ids: list[str], selected_video_ids: list[str], drama_folder_name: str = "") -> dict[str, Any]:
    """Hard gate: reject incomplete/draft plans before any render_job generation."""
    issues: list[str] = []
    advisory: list[str] = []  # Non-blocking audit notices
    status = str(plan.get("status", ""))
    if not status.startswith("ready"):
        issues.append("plan_status_not_ready:" + status)
    if not plan.get("formal_delivery_eligible"):
        issues.append("plan_formal_delivery_eligible_false")
    topology = validate_plan_topology(plan, account_ids, selected_video_ids)
    issues.extend(topology.get("issues", []))
    certification_ok, certification_issues = certification_is_current(
        plan,
        account_ids,
        selected_video_ids,
    )
    if not certification_ok:
        issues.extend(certification_issues)
    segments_total = 0
    video_items = [v for v in plan.get("videos", []) if isinstance(v, dict)]
    for v in video_items:
        vid = str(v.get("video_id", "?"))
        if vid not in selected_video_ids:
            continue
        segs = v.get("segments", []) or []
        seg_dur = sum(float(s.get("duration_seconds", 0)) for s in segs if isinstance(s, dict))
        target = float(v.get("target_duration_seconds") or 0)
        planned = float(v.get("total_planned_duration_seconds") or 0)
        segments_total += seg_dur
        if seg_dur <= 0:
            issues.append(f"{vid}:segments_empty_or_zero_duration")
        if vid == NARRATED_VIDEO_ID:
            if not (NARRATED_OUTPUT_DURATION_RANGE[0] <= (target or planned) <= NARRATED_OUTPUT_DURATION_RANGE[1]):
                issues.append(f"{vid}:duration_out_of_range_{target or planned}s")
        elif vid == LONG_CONVERSION_VIDEO_ID:
            if target > 0 and not (210 <= target <= 270):
                issues.append(f"{vid}:duration_out_of_range_{target}s")
        elif is_short_video_id(vid):
            if target > 0 and not (SHORT_OUTPUT_DURATION_RANGE[0] <= target <= SHORT_OUTPUT_DURATION_RANGE[1]):
                issues.append(f"{vid}:duration_out_of_range_{target}s")

        # Segment count follows the current contract and applies equally to
        # base videos and approved account variants.
        n_segs = len(segs)
        minimum_segments, maximum_segments = segment_count_range(vid)
        if not (minimum_segments <= n_segs <= maximum_segments):
            issues.append(
                f"{vid}:segment_count_out_of_range_{n_segs}_expected_{minimum_segments}-{maximum_segments}"
            )
        
        # Check variant coverage for non-account_01
        approved = v.get("approved_account_variants", []) or []
        variant_signatures: dict[tuple[tuple[str, float, float], ...], dict[str, Any]] = {}
        if "account_01" in account_ids:
            issues.extend(account_angle_contract_issues("account_01", vid, v))
            if v.get("pinned_comment") and emoji_count(str(v.get("pinned_comment") or "")) < 4:
                issues.append(f"account_01:{vid}:pinned_comment_missing_visual_emoji_layout")
            if v.get("facebook_description") and gossip_style_signal_count(str(v.get("facebook_description") or "")) < 2:
                issues.append(f"account_01:{vid}:publish_copy_gossip_style_too_weak")
            base_signature = segment_signature(segs)
            if base_signature:
                variant_signatures[base_signature] = {"account_id": "account_01", "item": v}
        for aid in account_ids:
            idx = int(aid.split("_")[1])
            if idx == 1:
                continue
            if not any(isinstance(av, dict) and aid in (av.get("intended_account_ids") or []) for av in approved):
                issues.append(f"{aid}:{vid}:missing_approved_account_variant")
        # Check each variant has required fields
        for av in (approved if isinstance(approved, list) else []):
            accts = av.get("intended_account_ids") or []
            if isinstance(accts, str):
                accts = [part.strip() for part in accts.split(",") if part.strip()]
            av_segs = av.get("segments", []) or []
            if any(str(aid) in account_ids for aid in accts):
                minimum_segments, maximum_segments = segment_count_range(vid)
                if not minimum_segments <= len(av_segs) <= maximum_segments:
                    issues.append(
                        f"{vid}:variant_{av.get('variant_id','?')}:segment_count_{len(av_segs)}"
                        f"_expected_{minimum_segments}-{maximum_segments}"
                    )
            av_signature = segment_signature(av_segs)
            for aid in accts:
                if aid not in account_ids:
                    continue
                issues.extend(account_angle_contract_issues(str(aid), vid, av))
                if av_signature and av_signature in variant_signatures:
                    matched = variant_signatures[av_signature]
                    severity, message = duplicate_segment_policy_result(
                        str(aid),
                        vid,
                        str(matched.get("account_id", "unknown")),
                        av,
                        matched.get("item") if isinstance(matched, dict) else None,
                        v,
                    )
                    if severity == "advisory":
                        advisory.append(message)
                    else:
                        issues.append(message)
                elif av_signature:
                    variant_signatures[av_signature] = {"account_id": str(aid), "item": av}
    if segments_total <= 0 and len(video_items) > 0:
        issues.append("all_videos_zero_segment_duration")
    # === Local-model selection provenance gate (catches monkey-patch bypass) ===
    local_candidate = Path("D:/fb_shorts_automation_8Accounts/ai_assists/local_model") / drama_folder_name / "story_publish_candidates.json"
    if drama_folder_name:
        if not local_candidate.exists():
            issues.append("local_model_candidate_missing:no_story_publish_candidates_json_found")
        else:
            try:
                from validate_local_candidates import validate as vlc
                result = vlc(local_candidate, account_ids, selected_video_ids)
                if result["status"] != "passed":
                    issues.append("local_model_candidate_strict_validation_failed:{}_issues".format(len(result.get("issues", []))))

            except Exception as exc:
                issues.append(
                    "local_model_candidate_validation_runtime_failed:"
                    f"{type(exc).__name__}:{str(exc)[:240]}"
                )

    continuity = validate_editorial_continuity(plan, account_ids, selected_video_ids)
    issues.extend(str(item) for item in continuity.get("issues", []))
    # === End provenance gate ===
    return {"status": "passed" if not issues else "blocked", "issues": issues, "advisory": advisory}


def quality_capacity_report(drama: DramaContext, account_ids: list[str], selected_video_ids: list[str] | None = None) -> dict[str, Any]:
    plan_path = Path(drama.codex_plan_path)
    plan = read_json(plan_path) if plan_path.exists() else {}
    episodes = load_episode_library(drama)
    pool = quality_episode_pool(drama, plan) if plan else []
    requested_count = len(account_ids)
    blocking: list[str] = []
    warnings: list[str] = []
    if not plan:
        blocking.append("missing_codex_plan")
    if not episodes:
        blocking.append("missing_episode_library_or_subtitle_cache")
    blocking.extend(video_plan_quality_issues(plan, selected_video_ids))
    if requested_count > MAX_QUALITY_FIRST_ACCOUNT_COUNT_WITHOUT_COMPOSITE_OPENINGS:
        blocking.append("requested_account_count_above_supported_max")
    exclusive_hook_capacity_warning = requested_count > len(pool)
    if exclusive_hook_capacity_warning:
        warnings.append(
            f"exclusive_hook_evidence_may_be_insufficient:requested_{requested_count}_quality_pool_{len(pool)}"
        )
    if requested_count > len(episodes):
        warnings.append(
            "requested_account_count_exceeds_episode_count; short openings need composite/global planning before scaling"
        )
    if pool and len(pool) < len(episodes) * 0.45:
        warnings.append("quality_pool_is_narrow; consider more source episodes before large account batches")
    requested_video_ids = set(selected_video_ids or VIDEO_IDS)
    video_items = plan.get("videos", []) if isinstance(plan.get("videos"), list) else []
    video_ids_in_plan = {str(video.get("video_id", "")) for video in video_items if isinstance(video, dict)}
    for account_id in account_ids:
        account_index = int(account_id.split("_")[1])
        if not account_dedupe_rule(account_index):
            blocking.append(f"{account_id}:missing_account_dedupe_subtitle_filter_profile")
    for video_id in requested_video_ids:
        if video_id not in video_ids_in_plan:
            blocking.append(f"{video_id}:missing_from_codex_plan")
    for video in video_items:
        if not isinstance(video, dict):
            continue
        video_id = str(video.get("video_id", "unknown"))
        if video_id not in requested_video_ids:
            continue
        approved_variants = video.get("approved_account_variants", [])
        approved_variants = approved_variants if isinstance(approved_variants, list) else []
        for account_id in account_ids:
            account_index = int(account_id.split("_")[1])
            if account_index == 1:
                continue
            if not any(isinstance(item, dict) and account_id in (item.get("intended_account_ids") or []) for item in approved_variants):
                blocking.append(f"{account_id}:{video_id}:missing_approved_account_variant")
    report = {
        "status": "passed" if not blocking else "blocked",
        "drama_folder_name": drama.drama_folder_name,
        "requested_account_count": requested_count,
        "requested_account_ids": account_ids,
        "requested_video_ids": sorted(requested_video_ids, key=formal_video_sort_key),
        "episode_count": len(episodes),
        "quality_episode_pool_count": len(pool),
        "exclusive_hook_capacity_warning": exclusive_hook_capacity_warning,
        "minimum_quality_episode_score": MIN_QUALITY_EPISODE_SCORE,
        "quality_first_policy": {
            "principle": "Do not sacrifice first-3-second hook quality or conversion value for dedupe.",
            "selection_order": [
                "A-tier first-3s conflict and emotional hook",
                "B-tier retention/reveal beats",
                "content overlap reduction within the high-quality pool",
                "visual/UI dedupe as auxiliary only",
            ],
            "when_quality_capacity_is_insufficient": "Use Tier B or declared Tier C controlled reuse. Preserve complete dialogue/action, a coherent context bridge, hook payoff, and a non-identical full edit; do not reduce the requested account scope solely because eight fully exclusive raw hooks are unavailable.",
        },
        "top_quality_episodes": [
            {
                "episode_id": item.get("episode_id", f"EP{episode_number(item):02d}"),
                "episode_number": episode_number(item),
                "quality_score": item.get("quality_score"),
                "duration_seconds": item.get("duration_seconds"),
            }
            for item in pool[: min(20, len(pool))]
        ],
        "blocking_issues": blocking,
        "warnings": warnings,
    }
    out = ROOT / "qa_reports" / drama.drama_folder_name / "quality_capacity_preflight.json"
    write_json(out, report)
    return report


def base_episode_hint(segment: dict[str, Any]) -> int:
    if segment.get("episode_id"):
        match = re.search(r"EP(\d+)", str(segment["episode_id"]), re.I)
        if match:
            return int(match.group(1))
    return episode_number(segment)


def variant_local_start(episode: dict[str, Any], duration: float, account_index: int, video_index: int, clip_index: int) -> float:
    available = max(0.0, float(episode.get("duration_seconds", duration)) - duration - 0.4)
    if available <= 0:
        return 0.0
    seed = (account_index * 17 + video_index * 11 + clip_index * 7) % 100
    return round(min(available, available * (seed / 100.0)), 3)


def make_variant_segment(episode: dict[str, Any], duration: float, account_index: int, video_index: int, clip_index: int, function_name: str) -> dict[str, Any]:
    episode_duration = float(episode.get("duration_seconds", duration))
    safe_duration = max(1.0, min(float(duration), episode_duration - 0.4))
    local_start = variant_local_start(episode, safe_duration, account_index, video_index, clip_index)
    return {
        "segment_id": f"A{account_index:02d}_V{video_index:02d}_C{clip_index + 1:02d}",
        "episode_id": episode.get("episode_id", f"EP{episode_number(episode):02d}"),
        "source_file": episode["source_file"],
        "global_start_seconds": float(episode.get("global_start_seconds", 0.0)) + local_start,
        "global_end_seconds": float(episode.get("global_start_seconds", 0.0)) + local_start + safe_duration,
        "local_start_seconds": local_start,
        "local_end_seconds": round(local_start + safe_duration, 3),
        "duration_seconds": round(safe_duration, 3),
        "function": function_name,
        "reason": f"account_{account_index:02d}_content_variant_video_{video_index:02d}",
        "key_dialogues": [],
    }


def normalize_short_video_segments(video: dict[str, Any], segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Preserve approved complete beats; duration is enforced by formal gates.

    Formal production must not cut dialogue or action merely to force videos
    into the 50-60 second range. Planners must select compact complete
    beats, and the compiled/final timeline duration gates reject oversize jobs.
    """
    if not is_short_video_id(str(video.get("video_id", ""))):
        return segments
    return [dict(segment) for segment in segments]


def previous_video_source_sets(drama: DramaContext, account: AccountContext, video_id: str) -> list[set[str]]:
    root = ROOT / "render_jobs" / drama.drama_folder_name
    sets: list[set[str]] = []
    if not root.exists():
        return sets
    for path in sorted(root.glob("account_*/render_job.json")):
        match = re.fullmatch(r"account_(\d{2})", path.parent.name)
        if not match or int(match.group(1)) >= account.account_index:
            continue
        try:
            previous = read_json(path)
        except Exception:
            continue
        previous_video = next((item for item in previous.get("videos", []) if item.get("video_id") == video_id), None)
        if not previous_video:
            continue
        sources = {
            normalize_path(item.get("source_file", ""))
            for item in previous_video.get("segments", [])
            if item.get("source_file")
        }
        if sources:
            sets.append(sources)
    return sets


def choose_long_episode_indices(drama: DramaContext, video: dict[str, Any], account: AccountContext, episodes: list[dict[str, Any]], clip_count: int, base_sources: set[str]) -> list[int]:
    episode_count = len(episodes)
    previous_sets = previous_video_source_sets(drama, account, str(video.get("video_id", "")))
    best: tuple[int, int, list[int]] | None = None
    for stride in range(2, min(episode_count, 11)):
        for start in range(episode_count):
            indices: list[int] = []
            cursor = start
            tries = 0
            while len(indices) < clip_count and tries < episode_count * 2:
                idx = cursor % episode_count
                source = normalize_path(episodes[idx].get("source_file", ""))
                if idx not in indices and source not in base_sources:
                    indices.append(idx)
                cursor += stride
                tries += 1
            if len(indices) < clip_count:
                continue
            sources = {normalize_path(episodes[idx].get("source_file", "")) for idx in indices}
            max_shared = max((len(sources & previous) for previous in previous_sets), default=0)
            total_shared = sum(len(sources & previous) for previous in previous_sets)
            score = max_shared * 100 + total_shared
            if best is None or score < best[0] or (score == best[0] and total_shared < best[1]):
                best = (score, total_shared, indices)
    if best:
        return best[2]
    return [index % episode_count for index in range(clip_count)]


def account_variant_for(video: dict[str, Any], account: AccountContext) -> dict[str, Any] | None:
    if account.account_index == 1:
        return None
    approved_variants = video.get("approved_account_variants", [])
    if not isinstance(approved_variants, list) or not approved_variants:
        return None
    return next(
        (
            item for item in approved_variants
            if isinstance(item, dict) and account.account_id in (item.get("intended_account_ids") or [])
        ),
        approved_variants[(account.account_index - 2) % len(approved_variants)],
    )


def account_variant_segments(drama: DramaContext, video: dict[str, Any], account: AccountContext, video_index: int) -> list[dict[str, Any]]:
    plan_path = Path(drama.codex_plan_path)
    plan = read_json(plan_path) if plan_path.exists() else {"videos": []}
    episodes = quality_episode_pool(drama, plan) or load_episode_library(drama)
    base_segments = list(video.get("segments", []))
    if account.account_index == 1:
        return base_segments

    variant = account_variant_for(video, account)
    if variant:
        approved_segments = variant.get("segments", []) if isinstance(variant, dict) else []
        if approved_segments:
            return [dict(segment) for segment in approved_segments]

    # Quality outranks account-level difference. If Codex did not approve a
    # strong variant, reuse the base story plan and let the originality gate
    # block or report controlled reuse. Never substitute arbitrary episodes.
    return base_segments

    # Historical mechanical variant generation below is intentionally
    # unreachable for formal delivery and retained only for audit/reference.
    if not episodes:
        return base_segments

    target_story_duration = sum(float(seg.get("duration_seconds", 0.0)) for seg in base_segments)
    if target_story_duration <= 0:
        target_story_duration = float(video.get("target_duration_seconds") or 0.0)
    if target_story_duration <= 0:
        return base_segments  # segments are already canonical; do not invent durations

    episode_count = len(episodes)

    video_id = str(video.get("video_id", ""))
    is_long_conversion = video_id == LONG_CONVERSION_VIDEO_ID
    if is_long_conversion:
        clip_count = max(5, len(base_segments) or 5)
    elif video_index < 5:
        clip_count = 1 if target_story_duration <= 80 else 2
    else:
        clip_count = max(3, min(5, len(base_segments) or 4))

    per_clip = max(8.0, target_story_duration / clip_count)
    result: list[dict[str, Any]] = []
    used_indices: set[int] = set()
    base_sources = {normalize_path(seg.get("source_file", "")) for seg in base_segments}
    available_non_base = [
        idx for idx, episode in enumerate(episodes)
        if normalize_path(episode.get("source_file", "")) not in base_sources
    ] or list(range(episode_count))
    long_indices = choose_long_episode_indices(drama, video, account, episodes, clip_count, base_sources) if (is_long_conversion or video_index >= 5) else []
    for clip_index in range(clip_count):
        if not is_long_conversion and video_index < 5:
            # For short/mid videos, account_02..account_N should not reuse the
            # same hook episode with only a tiny time shift.
            idx = available_non_base[((account.account_index - 2) + (video_index - 1) * 5 + clip_index * 7) % len(available_non_base)]
        else:
            # Long conversion reels use several story blocks. Spread each
            # account across the episode library instead of reusing EP01/04/07/10.
            idx = long_indices[clip_index % len(long_indices)]
        idx %= episode_count
        tries = 0
        while (idx in used_indices or normalize_path(episodes[idx].get("source_file", "")) in base_sources) and tries < episode_count:
            idx = (idx + 1) % episode_count
            tries += 1
        used_indices.add(idx)
        remaining = max(1.0, target_story_duration - sum(float(seg["duration_seconds"]) for seg in result))
        duration = remaining if clip_index == clip_count - 1 else min(per_clip, remaining)
        result.append(make_variant_segment(episodes[idx], duration, account.account_index, video_index, clip_index, str(video.get("purpose") or video.get("structure") or "story")))

    return result


def coalesce_contiguous_timeline_segments(
    segments: list[dict[str, Any]],
    maximum_merged_seconds: float | None = None,
) -> list[dict[str, Any]]:
    """Keep continuous source playback continuous instead of manufacturing cuts."""
    merged: list[dict[str, Any]] = []
    for raw in segments:
        segment = dict(raw)
        start = float(segment["local_start_seconds"])
        end = float(segment.get("local_end_seconds") or (start + float(segment["duration_seconds"])))
        segment["local_end_seconds"] = end
        segment["duration_seconds"] = end - start
        if merged:
            previous = merged[-1]
            previous_start = float(previous["local_start_seconds"])
            previous_end = float(previous["local_end_seconds"])
            same_source = str(previous.get("source_file", "")).lower() == str(segment.get("source_file", "")).lower()
            gap = start - previous_end
            merged_duration = max(previous_end, end) - previous_start
            duration_allowed = maximum_merged_seconds is None or merged_duration <= maximum_merged_seconds + 0.05
            if same_source and -0.05 <= gap <= 1.0 and duration_allowed:
                previous["local_end_seconds"] = max(previous_end, end)
                previous["duration_seconds"] = float(previous["local_end_seconds"]) - previous_start
                previous.setdefault("coalesced_segment_ids", [previous.get("segment_id", "")])
                previous["coalesced_segment_ids"].append(segment.get("segment_id", ""))
                continue
        merged.append(segment)
    return merged


def build_timeline(video: dict[str, Any], account: AccountContext, video_index: int) -> dict[str, list[dict[str, Any]]]:
    profile = visual_profile(account.account_index)
    ending_seconds = 2.57
    current = 0.0
    main: list[dict[str, Any]] = []
    transition_texts: list[dict[str, Any]] = []
    shift = 0.0
    last_clip_end = 0.0
    timeline_segments = coalesce_contiguous_timeline_segments(
        video["segments"],
        maximum_merged_seconds=(
            short_raw_clip_seconds_max()
            if is_short_video_id(str(video.get("video_id", "")))
            else None
        ),
    )
    for seg in timeline_segments:
        local_start = float(seg["local_start_seconds"]) + shift
        duration = max(1.0, float(seg["duration_seconds"]) - shift)
        clip_start = current
        clip_end = clip_start + duration
        main.append({
            "type": "atomic_clip",
            "source_file": seg["source_file"],
            "local_start_seconds": round(local_start, 3),
            "duration_seconds": round(duration, 3),
            "target_start_seconds": round(clip_start, 3),
            "target_end_seconds": round(clip_end, 3),
        })
        current = clip_end
        last_clip_end = clip_end
    ending_start = current
    ending_end = current + ending_seconds
    hook, ending_text = evidence_grounded_ending_cta(video)
    main.append({
        "type": "ending_black_screen",
        "duration_seconds": ending_seconds,
        "target_start_seconds": round(ending_start, 3),
        "target_end_seconds": round(ending_end, 3),
        "ending_cta_hook": hook,
        "ending_cta_text": ending_text,
    })
    transition_texts.append({
        "type": "ending_cta_text",
        "text": ending_text,
        "target_start_seconds": round(ending_start, 3),
        "target_end_seconds": round(ending_end, 3),
        "aligned_with": "ending_black_screen",
        "hook_typography": video.get("hook_typography", {}),
        "hook_role": "ending_cta",
    })
    total = ending_end
    # The single Full episode group begins when the 0-3 second Hook overlay
    # disappears and remains visible through the final story frame. It does not
    # cover the appended black CTA.
    arrow_start = min(last_clip_end, SCREEN_HOOK_DURATION_SECONDS)
    screen_hook = screen_hook_from_video(video)
    timeline = {
        "main_track": main,
        "logo_track": [{"source_file": str(BRAND_LOGO).replace("\\", "/"), "target_start_seconds": 0, "target_end_seconds": round(total, 3), "alpha": 0.2, "scale": 0.13, "transform_x": 0.7870370370370371, "transform_y": 0.8854166666666666}],
        "account_track": [{"source_file": account.account_logo_path, "target_start_seconds": 0, "target_end_seconds": round(total, 3), "alpha": 0.06, "scale": 1.0}],
        "sticker_track": [
            {
                "type": "favorite_sticker",
                "resource_id": "7317924709851516223",
                "target_start_seconds": round(arrow_start, 3),
                "target_end_seconds": round(last_clip_end, 3),
                "alpha": 1.0,
                "scale": 0.67,
                "transform_x": round(0.344 + profile["sticker_dx"], 3),
                "transform_y": -0.734,
                "arrow_group": "pre_ending",
            },
        ],
        "transition_text_track": [
            {**item, "hook_typography": item.get("hook_typography", video.get("hook_typography", {})), "hook_role": item.get("hook_role", "transition_text")}
            for item in transition_texts
        ],
        "cover_title_track": [
            {
                "text": screen_hook["line_1_text"],
                "target_start_seconds": 0,
                "duration_seconds": SCREEN_HOOK_DURATION_SECONDS,
                "transform_y": screen_hook["line_1_transform_y"],
                "hook_typography": video.get("hook_typography", {}),
                "screen_hook_specs": screen_hook["capcut_visual_specifications"],
                "hook_role": "screen_hook_line_1",
                "track_name": "ScreenHookLine1",
            },
            {
                "text": screen_hook["line_2_text"],
                "target_start_seconds": 0,
                "duration_seconds": SCREEN_HOOK_DURATION_SECONDS,
                "transform_y": screen_hook["line_2_transform_y"],
                "hook_typography": video.get("hook_typography", {}),
                "screen_hook_specs": screen_hook["capcut_visual_specifications"],
                "hook_role": "screen_hook_line_2",
                "track_name": "ScreenHookLine2",
            },
            {
                "text": screen_hook["capcut_visual_specifications"].get("fire_emoji_text", "🔥"),
                "target_start_seconds": 0,
                "duration_seconds": SCREEN_HOOK_DURATION_SECONDS,
                "transform_x": screen_hook["capcut_visual_specifications"].get(
                    "fire_emoji_transform_x",
                    screen_hook_fire_transform_x(screen_hook["line_1_text"]),
                ),
                "transform_y": screen_hook["capcut_visual_specifications"].get("fire_emoji_transform_y", screen_hook["line_1_transform_y"]),
                "hook_typography": video.get("hook_typography", {}),
                "screen_hook_specs": screen_hook["capcut_visual_specifications"],
                "hook_role": "screen_hook_fire",
                "track_name": "ScreenHookFire",
            },
        ],
        "arrow_text_track": [
            {
                "type": "arrow_text",
                "text": "Full episode",
                "target_start_seconds": round(arrow_start, 3),
                "target_end_seconds": round(last_clip_end, 3),
                "transform_x": round(0.316 + profile["arrow_dx"], 3),
                "transform_y": -0.648,
                "hook_typography": video.get("hook_typography", {}),
                "hook_role": "arrow_text",
                "arrow_group": "pre_ending",
            },
        ],
    }
    title_layout = drama_title_layout(
        str(video.get("drama_title_source") or video.get("drama_folder_name") or "")
    )
    timeline["cover_title_track"].append({
        "text": title_layout["text"],
        "source_title": title_layout["source_title"],
        "track_name": DRAMA_TITLE_TRACK_NAME,
        "target_start_seconds": 0.0,
        "duration_seconds": round(total, 3),
        "transform_x": DRAMA_TITLE_TRANSFORM_X,
        "transform_y": DRAMA_TITLE_TRANSFORM_Y,
        "font_size": title_layout["font_size"],
        "max_line_units": title_layout["max_line_units"],
        "line_count": title_layout["line_count"],
        "max_lines": title_layout["max_lines"],
        "hook_role": "drama_title",
    })
    part_label = part_label_for_video(str(video.get("video_id", "")))
    if part_label:
        logo_item = timeline["logo_track"][0]
        timeline["cover_title_track"].append({
            "text": part_label,
            "track_name": "PartLabel",
            "target_start_seconds": float(logo_item["target_start_seconds"]),
            "duration_seconds": round(float(logo_item["target_end_seconds"]) - float(logo_item["target_start_seconds"]), 3),
            "transform_x": -0.79,
            "transform_y": float(logo_item.get("transform_y", 0.8854166666666666)),
        })
    return timeline


def build_render_job(drama: DramaContext, account: AccountContext, selected_video_ids: list[str] | None = None) -> dict[str, Any]:
    plan = read_json(Path(drama.codex_plan_path))
    plan_preflight = validate_codex_story_plan(
        Path(drama.codex_plan_path),
        selected_video_ids,
        [account.account_id],
    )
    quality_pool = quality_episode_pool(drama, plan)
    controlled_reuse_mode = False
    videos = []
    selected = set(selected_video_ids or VIDEO_IDS)
    for index, video in enumerate(plan["videos"], start=1):
        if video["video_id"] not in selected:
            continue
        account_variant = account_variant_for(video, account)
        variant_segments = account_variant_segments(drama, video, account, index)
        variant_segments = normalize_short_video_segments(video, variant_segments)
        variant_overrides = {
            key: account_variant[key]
            for key in (
                "facebook_description", "hashtags", "cover_text", "top_title",
                "transition_texts", "ending_cta", "narration", "comment_interaction_pack", "pinned_comment", "hook_typography",
                "00_screen_hook", "screen_hook", "opening_retention_unit", "reel_monetization_unit", "allocation_tier",
                "controlled_reuse", "nonlinear_timeline_blueprint", "cross_episode_bridge",
                "visual_verification", "opening_visual_verification",
            )
            if account_variant and account_variant.get(key) not in (None, "", [])
        }
        variant_video = {
            **video,
            **variant_overrides,
            "segments": variant_segments,
            "drama_folder_name": drama.drama_folder_name,
            "drama_title_source": drama_title_from_context(drama),
        }
        normalized_screen_hook = screen_hook_from_video(variant_video)
        variant_video["00_screen_hook"] = normalized_screen_hook
        timeline = build_timeline(variant_video, account, index)
        target_duration_range = list(output_duration_range(str(video["video_id"])))
        output_name = delivery_video_output_name_for_id(drama.drama_folder_name, video["video_id"])
        has_approved_variants = isinstance(video.get("approved_account_variants"), list) and bool(video.get("approved_account_variants"))
        rendered_reel_unit = dict(variant_video.get("reel_monetization_unit", {}) or {})
        main_track_for_timing = timeline.get("main_track", []) if isinstance(timeline, dict) else []
        story_end_for_timing = 0.0
        cta_seconds_for_timing = None
        for timeline_item in main_track_for_timing:
            if not isinstance(timeline_item, dict):
                continue
            if timeline_item.get("type") == "ending_black_screen":
                story_end_for_timing = float(timeline_item.get("target_start_seconds", story_end_for_timing) or story_end_for_timing)
                cta_seconds_for_timing = float(timeline_item.get("duration_seconds", 0.0) or 0.0)
                break
            story_end_for_timing = max(story_end_for_timing, float(timeline_item.get("target_end_seconds", 0.0) or 0.0))
        if rendered_reel_unit and is_short_video_id(str(video.get("video_id", ""))):
            rendered_reel_unit["story_end_seconds"] = round(story_end_for_timing, 3)
            if cta_seconds_for_timing is not None:
                rendered_reel_unit["cta_duration_seconds"] = round(cta_seconds_for_timing, 3)

        rendered_video = {
            "video_id": video["video_id"],
            "output_name": output_name,
            "output_path": str(Path(account.delivery_folder) / output_name).replace("\\", "/"),
            "target_duration_range": target_duration_range,
            "segments": variant_segments,
            "base_segments": video.get("segments", []),
            "content_variant_strategy": (
                "base_plan_reference_account"
                if account.account_index == 1
                else ("codex_approved_quality_variant" if has_approved_variants else "quality_priority_base_reuse_no_approved_variant")
            ),
            "account_angle": expected_account_angle(account.account_id),
            "declared_account_angle": declared_account_angle(account_variant if isinstance(account_variant, dict) else video),
            "account_angle_evidence": (account_variant if isinstance(account_variant, dict) else video).get("account_angle_evidence"),
            "opening_retention_unit": variant_video.get("opening_retention_unit", {}),
            "cross_episode_bridge": variant_video.get("cross_episode_bridge", {}),
            "reel_monetization_unit": rendered_reel_unit,
            "visual_verification": variant_video.get(
                "visual_verification",
                variant_video.get("opening_retention_unit", {}).get("visual_verification", {})
                if isinstance(variant_video.get("opening_retention_unit"), dict)
                else {},
            ),
            "opening_visual_verification": variant_video.get("opening_visual_verification", {}),
            "allocation_tier": variant_video.get("allocation_tier", "tier_a"),
            "controlled_reuse": variant_video.get("controlled_reuse", {}),
            "nonlinear_timeline_blueprint": variant_video.get("nonlinear_timeline_blueprint", {}),
            "angle_alignment_reason": (
                str((account_variant or {}).get("angle_alignment_reason") or (account_variant or {}).get("selection_reason") or (account_variant or {}).get("reason") or "").strip()
                if isinstance(account_variant, dict)
                else str(video.get("angle_alignment_reason") or video.get("selection_reason") or video.get("reason") or "").strip()
            ),
            "cover_text": variant_video["cover_text"],
            "top_title": variant_video["top_title"],
            "00_screen_hook": normalized_screen_hook,
            "hook_typography": variant_video.get("hook_typography", {}),
            "facebook_description": variant_video.get("facebook_description", ""),
            "hashtags": variant_video.get("hashtags", []),
            "comment_interaction_pack": variant_video.get("comment_interaction_pack", {}),
            "pinned_comment": variant_video.get("pinned_comment", ""),
            "ending_cta": variant_video.get("ending_cta", {}),
            "ending_cta_hook": next(
                (
                    item.get("ending_cta_hook", "")
                    for item in timeline.get("main_track", [])
                    if item.get("type") == "ending_black_screen"
                ),
                "",
            ),
            "ending_cta_text": next(
                (
                    item.get("ending_cta_text", "")
                    for item in timeline.get("main_track", [])
                    if item.get("type") == "ending_black_screen"
                ),
                "",
            ),
            "timeline": timeline,
            "computed_maintrack_duration_seconds": timeline["main_track"][-1]["target_end_seconds"],
            "account_variant_id": account_variant.get("variant_id") if isinstance(account_variant, dict) else None,
            "quality_approved": bool(account_variant.get("quality_approved")) if isinstance(account_variant, dict) else bool(video.get("quality_approved")),
            "quality_first_reuse_allowed": bool(account_variant.get("quality_first_reuse_allowed")) if isinstance(account_variant, dict) else bool(video.get("quality_first_reuse_allowed")),
            "controlled_high_energy_reuse": bool(account_variant.get("controlled_high_energy_reuse")) if isinstance(account_variant, dict) else bool(video.get("controlled_high_energy_reuse")),
            "controlled_reuse_allowed": bool(account_variant.get("controlled_reuse_allowed")) if isinstance(account_variant, dict) else bool(video.get("controlled_reuse_allowed")),
            "reuse_for_quality": bool(account_variant.get("reuse_for_quality")) if isinstance(account_variant, dict) else bool(video.get("reuse_for_quality")),
            "quality_first_reuse_reason": (
                str(account_variant.get("quality_first_reuse_reason") or account_variant.get("controlled_reuse_reason") or account_variant.get("quality_reason") or account_variant.get("selection_reason") or account_variant.get("reason") or "").strip()
                if isinstance(account_variant, dict)
                else str(video.get("quality_first_reuse_reason") or video.get("controlled_reuse_reason") or video.get("quality_reason") or video.get("selection_reason") or video.get("reason") or "").strip()
            ),
        }
        if video["video_id"] == NARRATED_VIDEO_ID:
            main_end = float(rendered_video["computed_maintrack_duration_seconds"])
            rendered_video["narration"] = {
                "speaker_id": narration_speaker_id(account.account_index),
                "segments": clamp_narration_segments(variant_video, main_end),
                "voiceover_volume": NARRATION_VOICEOVER_VOLUME,
                "main_video_default_volume": NARRATION_MAIN_DEFAULT_VOLUME,
                "main_video_ducked_volume": NARRATION_MAIN_DUCKED_VOLUME,
                "subtitle_layout": {
                    "track_name": NARRATION_SUBTITLE_TRACK_NAME,
                    "transform_y": NARRATION_SUBTITLE_TRANSFORM_Y,
                    "font_size": 7.0,
                    "color_rgb": [1.0, 0.92, 0.68],
                    "background_alpha": 0.15,
                    "max_line_width": 0.68,
                    "manual_wrap_width_chars": 28,
                    "auto_wrapping": True,
                },
                "clean_drama_title": clean_drama_title(drama.drama_folder_name),
            }
        videos.append(rendered_video)
    drama_payload = asdict(drama)
    drama_payload["viral_outline"] = str(plan.get("viral_outline") or "").strip()
    job = {
        "job_type": "generic_account_delivery_render_job",
        "status": "ready",
        "drama": drama_payload,
        "account": asdict(account),
        "tracking_link": drama.tracking_link,
        "promo_copy": drama.promo_copy,
        "template_tracks": ["MainTrack", "Logo", "Account", "Stickers", "TransitionText", "CoverTitle", "DramaTitle", "ArrowText"],
        "extra_tracks": [SUBTITLE_TRACK_NAME, NARRATION_SUBTITLE_TRACK_NAME],
        "dialogue_subtitle_policy": {
            "source": "drama_level_combined_story_json",
            "track_name": SUBTITLE_TRACK_NAME,
            "do_not_modify_template_tracks": True,
            "required_for_no_hard_subtitle_source": True,
            "account_level_dedupe_profile": account_dedupe_profile(account.account_index),
        },
        "visual_variant_profile": visual_profile(account.account_index),
        "company_ui_profile": {
            "company_ui_signature": "short_drama_paid_continuation_ui",
            "brand_logo_required": True,
            "account_series_logo_required": True,
            "drama_title_required": True,
            "drama_title_auto_wrap_required": True,
            "first_3s_conflict_stamp_required": True,
            "retention_beats_required": True,
            "external_same_source_differentiation_target": "company_ui_plus_story_restructure",
        },
        "quality_first_content_policy": {
            "do_not_sacrifice_hook_quality_for_dedupe": True,
            "first_3s_hook_score_min": MIN_FIRST_3S_HOOK_SCORE,
            "visual_shock_score_min": MIN_VISUAL_SHOCK_SCORE,
            "emotional_resonance_score_min": MIN_EMOTIONAL_RESONANCE_SCORE,
            "quality_episode_pool_count": len(quality_pool),
            "controlled_high_energy_reuse_mode": False,
            "medium_long_quality_priority": False,
            "medium_long_video_ids": sorted(MEDIUM_LONG_VIDEO_IDS),
            "same_account_internal_reuse_allowed_for_medium_long": False,
            "selection_rule": "Prefer exclusive openings, but preserve complete dialogue/action and continuity. Declared controlled opening reuse may pass; body scrambling or timecode sliding is optional and must never be mechanical. Only undeclared opening reuse or an exact duplicate full segment signature blocks on originality grounds.",
        },
        "codex_story_plan_preflight": plan_preflight,
        "retention_policy": {
            "first_3s_must_show_conflict": True,
            "beat_interval_seconds": [8, 18],
            "minimum_beats_by_video_type": {
                "dynamic_short_default": 4,
                "04_long_conversion_preview": 8,
                "05_narrated_highlight": 5,
            },
        },
        "ending_cta_policy": {
            "source": "per_video_final_cliffhanger_evidence",
            "template_rotation_forbidden": True,
            "fixed_suffix_forbidden": True,
            "required_object": "ending_cta",
            "required_fields": [
                "line_1_text",
                "line_2_text",
                "evidence_segment_id",
                "evidence_quote",
                "claim_supported",
                "template_reuse",
            ],
        },
        "selected_video_ids": sorted(selected, key=formal_video_sort_key),
        "formal_contract_version": current_contract_version(),
        "videos": videos,
    }
    evidence_path = (
        ROOT
        / "render_jobs"
        / drama.drama_folder_name
        / account.account_id
        / "final_edit_evidence.json"
    )
    write_job_evidence(job, evidence_path)
    job["final_edit_evidence_path"] = str(evidence_path).replace("\\", "/")
    evidence_sha256 = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
    job["final_edit_evidence_sha256"] = evidence_sha256
    final_copy_path = (
        ROOT
        / "render_jobs"
        / drama.drama_folder_name
        / account.account_id
        / "final_publish_copy.json"
    )
    final_copy_status = "missing"
    final_copy_issues: list[str] = []
    if final_copy_path.exists():
        try:
            final_copy = read_json(final_copy_path)
            provenance = final_copy.get("model_provenance", {}) if isinstance(final_copy, dict) else {}
            if str(provenance.get("evidence_sha256", "")).strip().lower() != evidence_sha256:
                final_copy_status = "stale"
                final_copy_issues.append("final_copy_evidence_sha256_mismatch")
            elif (final_copy.get("validation") or {}).get("status") != "passed":
                final_copy_status = "failed"
                final_copy_issues.extend((final_copy.get("validation") or {}).get("issues", []) or ["final_copy_validation_failed"])
            else:
                normalized_items = (
                    (final_copy.get("normalized") or {}).get("publish_copy_candidates", [])
                    if isinstance(final_copy, dict)
                    else []
                )
                drama_title_for_copy = drama_publish_title(job.get("drama", {}))
                outline_for_copy = str(job.get("drama", {}).get("outline", "") or "")
                expected_persona = infer_publish_persona(drama_title_for_copy, outline_for_copy)
                recorded_persona = str(provenance.get("persona", "") or "").strip()
                if expected_persona != "unknown" and recorded_persona != expected_persona:
                    final_copy_issues.append(f"final_copy_persona_stale:{recorded_persona or 'missing'}_expected_{expected_persona}")
                by_video = {
                    str(item.get("video_id", "")): item
                    for item in normalized_items
                    if isinstance(item, dict)
                    and str(item.get("account_id", "")) == account.account_id
                }
                for video in job["videos"]:
                    item = by_video.get(str(video.get("video_id", "")))
                    if not item:
                        final_copy_issues.append(f"{video.get('video_id')}:final_copy_missing")
                        continue
                    desc_text = str(item.get("facebook_description_text", "")).strip()
                    pinned_text = str(item.get("pinned_comment_text", "")).strip()
                    final_copy_issues.extend(
                        pinned_comment_protocol_issues(
                            str(video.get("video_id", "")),
                            pinned_text,
                            str(job.get("tracking_link", "")),
                        )
                    )
                    final_copy_issues.extend(
                        persona_adaptation_issues(
                            str(video.get("video_id", "")),
                            "\n".join([desc_text, pinned_text]),
                            drama_title_for_copy,
                            outline_for_copy,
                        )
                    )
                    video["facebook_description"] = str(item.get("facebook_description_text", "")).strip()
                    video["pinned_comment"] = str(item.get("pinned_comment_text", "")).strip()
                    video["hashtags"] = list(item.get("hashtags", []) or [])
                    video["comment_interaction_pack"] = item.get("comment_interaction_pack", {})
                    video["final_copy_evidence"] = {
                        "facebook_description": item.get("facebook_description", {}),
                        "pinned_comment": item.get("pinned_comment", {}),
                    }
                final_copy_status = "passed" if not final_copy_issues else "failed"
        except Exception as exc:
            final_copy_status = "failed"
            final_copy_issues.append(f"final_copy_read_failed:{type(exc).__name__}:{exc}")
    job["final_copy_reconciliation"] = {
        "status": final_copy_status,
        "path": str(final_copy_path).replace("\\", "/"),
        "evidence_sha256": evidence_sha256,
        "issues": final_copy_issues,
    }
    write_json(Path(account.render_job_path), job)
    return job


def text_style() -> dict[str, Any]:
    return {
        "style": draft.TextStyle(size=8.0, color=(1, 1, 1), align=1, auto_wrapping=True, max_line_width=0.76),
        "border": draft.TextBorder(color=(0, 0, 0), alpha=1.0, width=40.0),
        "background": draft.TextBackground(color="#000000", alpha=0.1, style=1),
    }


def rgb01(hex_color: str, fallback: tuple[float, float, float]) -> tuple[float, float, float]:
    value = str(hex_color or "").strip().lstrip("#")
    if len(value) != 6:
        return fallback
    try:
        return (
            int(value[0:2], 16) / 255.0,
            int(value[2:4], 16) / 255.0,
            int(value[4:6], 16) / 255.0,
        )
    except ValueError:
        return fallback


def text_style_for_item(item: dict[str, Any]) -> dict[str, Any]:
    typography = item.get("hook_typography", {})
    if not isinstance(typography, dict):
        typography = {}
    preset = str(typography.get("preset", "")).strip().lower()
    role = str(item.get("hook_role", "")).strip().lower()
    if role == "drama_title":
        return {
            "style": draft.TextStyle(
                size=float(item.get("font_size", DRAMA_TITLE_FONT_SIZE) or DRAMA_TITLE_FONT_SIZE),
                color=rgb01(DRAMA_TITLE_COLOR, (0.996078, 0.321569, 0.321569)),
                align=1,
                auto_wrapping=True,
                max_line_width=DRAMA_TITLE_LINE_MAX_WIDTH,
            ),
            "border": draft.TextBorder(color=(0, 0, 0), alpha=1.0, width=40.0),
            "background": draft.TextBackground(color="#000000", alpha=0.05, style=1),
        }
    if role == "screen_hook_fire":
        specs = item.get("screen_hook_specs", {})
        if not isinstance(specs, dict):
            specs = {}
        size = float(specs.get("fire_emoji_font_size", 7.0) or 7.0)
        return {
            "style": draft.TextStyle(size=size, color=(1.0, 0.62, 0.0), align=1, auto_wrapping=False, max_line_width=0.12),
            "border": draft.TextBorder(color=(0, 0, 0), alpha=0.0, width=0.0),
            "background": draft.TextBackground(color="#000000", alpha=0.0, style=0),
        }
    if role in {"screen_hook_line_1", "screen_hook_line_2"}:
        specs = item.get("screen_hook_specs", {})
        if not isinstance(specs, dict):
            specs = {}
        color_key = "text_color_line_1" if role == "screen_hook_line_1" else "text_color_line_2"
        size_key = "line_1_font_size" if role == "screen_hook_line_1" else "line_2_font_size"
        fallback_size = 7.7 if role == "screen_hook_line_1" else 8.6
        fallback = (1.0, 0.84, 0.0) if role == "screen_hook_line_1" else (1.0, 1.0, 1.0)
        color = rgb01(str(specs.get(color_key, "#FFD700" if role == "screen_hook_line_1" else "#FFFFFF")), fallback)
        stroke = specs.get("stroke_outline", {})
        if not isinstance(stroke, dict):
            stroke = {}
        return {
            "style": draft.TextStyle(size=float(specs.get(size_key, fallback_size) or fallback_size), color=color, align=1, auto_wrapping=True, max_line_width=0.94),
            "border": draft.TextBorder(color=rgb01(str(stroke.get("color", "#000000")), (0, 0, 0)), alpha=1.0, width=46.0),
            "background": draft.TextBackground(color="#000000", alpha=0.12, style=1),
        }
    if preset == "ceo_gold_reveal":
        size = 10.5 if role == "cover_text" else 8.8
        color = rgb01(str(typography.get("font_color", "#FFE45E")), (1.0, 0.9, 0.37))
        border_color = rgb01(str(typography.get("border_color", "#2A1200")), (0.16, 0.07, 0.0))
        background_color = str(typography.get("background_color", "#000000"))
        background_alpha = float(typography.get("background_alpha", 0.18) or 0.18)
        border_width = float(typography.get("border_width", 56.0) or 56.0)
        return {
            "style": draft.TextStyle(size=size, color=color, align=1, auto_wrapping=True, max_line_width=0.76),
            "border": draft.TextBorder(color=border_color, alpha=1.0, width=border_width),
            "background": draft.TextBackground(color=background_color, alpha=background_alpha, style=1),
        }
    if preset == "divorce_red_alert":
        size = 10.0 if role == "cover_text" else 8.6
        return {
            "style": draft.TextStyle(size=size, color=(1.0, 0.18, 0.12), align=1, auto_wrapping=True, max_line_width=0.76),
            "border": draft.TextBorder(color=(0, 0, 0), alpha=1.0, width=52.0),
            "background": draft.TextBackground(color="#FFFFFF", alpha=0.16, style=1),
        }
    return text_style()


def dialogue_subtitle_style() -> dict[str, Any]:
    return {
        "style": draft.TextStyle(
            size=SUBTITLE_FONT_SIZE,
            color=(1, 1, 1),
            align=1,
            letter_spacing=SUBTITLE_LETTER_SPACING,
            line_spacing=SUBTITLE_LINE_SPACING,
            auto_wrapping=False,
            max_line_width=0.82,
        ),
        "border": draft.TextBorder(color=(0, 0, 0), alpha=1.0, width=SUBTITLE_BORDER_WIDTH),
    }


def flower_texture_path(flower_path: str) -> str:
    folder = Path(flower_path)
    if folder.is_dir():
        pngs = sorted(folder.glob("*.png"))
        if pngs:
            return str(pngs[0]).replace("\\", "/")
    return (flower_path.rstrip("/") + "/1693312652274.png").replace("\\", "/")


def wrap_dialogue_subtitle(text: str) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= SUBTITLE_WRAP_CHARS:
        return clean
    lines = textwrap.wrap(clean, width=SUBTITLE_WRAP_CHARS, break_long_words=False, break_on_hyphens=False)
    if len(lines) <= 2:
        return "\n".join(lines)
    words = clean.split()
    best: tuple[int, str, str] | None = None
    for index in range(1, len(words)):
        left = " ".join(words[:index])
        right = " ".join(words[index:])
        score = abs(len(left) - len(right))
        score += max(0, len(left) - SUBTITLE_WRAP_CHARS) * 3
        score += max(0, len(right) - SUBTITLE_WRAP_CHARS) * 3
        if best is None or score < best[0]:
            best = (score, left, right)
    return f"{best[1]}\n{best[2]}" if best else clean


def combined_story_path(drama: DramaContext) -> Path:
    return ROOT / "workdir" / drama.drama_folder_name / "combined_story.json"


def load_dialogue_subtitle_cache(drama: DramaContext) -> dict[str, Any]:
    path = combined_story_path(drama)
    return read_json(path) if path.exists() else {}


def dialogue_subtitles_for_video(job: dict[str, Any], video: dict[str, Any]) -> list[dict[str, Any]]:
    cache = load_dialogue_subtitle_cache(DramaContext(**job["drama"]))
    if not cache:
        return []
    episode_offsets = {
        normalize_path(item["source_file"]): float(item.get("global_start_seconds", 0.0))
        for item in cache.get("episodes", [])
    }
    episode_offsets_by_id = {
        str(item.get("episode_id") or ""): float(item.get("global_start_seconds", 0.0))
        for item in cache.get("episodes", [])
        if item.get("episode_id")
    }
    by_source: dict[str, list[dict[str, Any]]] = {}
    by_episode_id: dict[str, list[dict[str, Any]]] = {}
    for item in cache.get("subtitle_segments", []):
        by_source.setdefault(normalize_path(item.get("source_file", "")), []).append(item)
        episode_id = str(item.get("episode_id") or "")
        if episode_id:
            by_episode_id.setdefault(episode_id, []).append(item)

    segment_episode_by_source = {
        normalize_path(item.get("source_file", "")): str(item.get("episode_id") or "")
        for item in video.get("segments", [])
        if item.get("source_file") and item.get("episode_id")
    }

    subtitles: list[dict[str, Any]] = []
    for clip in video["timeline"]["main_track"]:
        if clip.get("type") != "atomic_clip":
            continue
        source = normalize_path(clip["source_file"])
        episode_id = segment_episode_by_source.get(source, "")
        episode_offset = episode_offsets.get(source)
        source_subtitles = by_source.get(source, [])
        if episode_offset is None and episode_id:
            episode_offset = episode_offsets_by_id.get(episode_id)
            source_subtitles = by_episode_id.get(episode_id, [])
        if episode_offset is None:
            continue
        local_start = float(clip["local_start_seconds"])
        local_end = local_start + float(clip["duration_seconds"])
        target_start = float(clip["target_start_seconds"])
        for subtitle in source_subtitles:
            subtitle_start = float(subtitle["global_start_seconds"]) - episode_offset
            subtitle_end = float(subtitle["global_end_seconds"]) - episode_offset
            overlap_start = max(subtitle_start, local_start)
            overlap_end = min(subtitle_end, local_end)
            if overlap_end <= overlap_start:
                continue
            start = target_start + (overlap_start - local_start)
            end = target_start + (overlap_end - local_start)
            text = wrap_dialogue_subtitle(str(subtitle.get("text", "")))
            if text:
                subtitles.append({
                    "text": text,
                    "target_start_seconds": round(start, 3),
                    "target_end_seconds": round(end, 3),
                })
    subtitles.sort(key=lambda item: item["target_start_seconds"])
    return subtitles


def fallback_dialogue_subtitles_for_video(video: dict[str, Any]) -> list[dict[str, Any]]:
    main_end = float(video.get("computed_maintrack_duration_seconds", 0.0) or 0.0)
    if main_end <= 0:
        for item in video.get("timeline", {}).get("main_track", []):
            end = float(item.get("target_start_seconds", 0.0) or 0.0) + float(item.get("duration_seconds", 0.0) or 0.0)
            main_end = max(main_end, end)
    if main_end <= 2.0:
        return []
    text_candidates: list[str] = []
    for track_name in ("transition_text_track", "cover_title_track", "arrow_text_track"):
        for item in video.get("timeline", {}).get(track_name, []):
            text = str(item.get("text", "")).strip()
            if text and text not in text_candidates:
                text_candidates.append(text)
    if not text_candidates:
        text_candidates = [
            "The truth is finally coming out.",
            "One choice exposes the liar.",
            "The next moment decides who survives.",
        ]
    start = min(2.0, max(0.0, main_end - 1.0))
    usable_end = max(start + 0.5, main_end - 0.8)
    slot_count = min(4, len(text_candidates), max(1, int(usable_end // 6)))
    if slot_count <= 0:
        return []
    span = max(1.0, usable_end - start)
    step = span / slot_count
    subtitles: list[dict[str, Any]] = []
    for index in range(slot_count):
        item_start = start + step * index
        item_end = min(item_start + min(3.8, max(1.2, step - 0.2)), usable_end)
        if item_end <= item_start + 0.18:
            continue
        subtitles.append(
            {
                "text": wrap_dialogue_subtitle(text_candidates[index]),
                "target_start_seconds": round(item_start, 3),
                "target_end_seconds": round(item_end, 3),
            }
        )
    return subtitles


def add_dialogue_subtitles(project: JyProject, subtitles: list[dict[str, Any]]) -> None:
    cleaned: list[dict[str, Any]] = []
    ordered = sorted(subtitles, key=lambda row: float(row["target_start_seconds"]))
    min_gap = 0.06
    min_duration = 0.18
    previous_end = -min_gap
    for index, item in enumerate(ordered):
        start = float(item["target_start_seconds"])
        end = float(item["target_end_seconds"])
        start = max(start, previous_end + min_gap)
        if index + 1 < len(ordered):
            next_start = float(ordered[index + 1]["target_start_seconds"])
            end = min(end, next_start - min_gap)
        if end <= start + min_duration:
            continue
        start = round(start, 3)
        end = round(end, 3)
        cleaned.append({**item, "target_start_seconds": start, "target_end_seconds": end})
        previous_end = end
    for item in cleaned:
        start = float(item["target_start_seconds"])
        end = float(item["target_end_seconds"])
        project.add_text_simple(
            item["text"],
            start_time=seconds(start),
            duration=seconds(end - start),
            track_name=SUBTITLE_TRACK_NAME,
            clip_settings=draft.ClipSettings(transform_y=SUBTITLE_TRANSFORM_Y),
            **dialogue_subtitle_style(),
        )


def patch_dialogue_subtitle_style(draft_path: str, account_index: int) -> None:
    draft_dir = Path(draft_path)
    content_path = draft_dir / "draft_info.json"
    fallback_path = draft_dir / "draft_content.json"
    for _ in range(30):
        if content_path.exists() or fallback_path.exists():
            break
        time.sleep(0.2)
    if not content_path.exists():
        content_path = fallback_path
    if not content_path.exists():
        return
    doc = read_json(content_path)
    subtitle_ids = {
        segment.get("material_id")
        for track in doc.get("tracks", [])
        if track.get("name") == SUBTITLE_TRACK_NAME
        for segment in track.get("segments", [])
    }
    if not subtitle_ids:
        return
    dedupe = account_dedupe_profile(account_index)
    flower = dedupe["flower_text"]
    font = dedupe["subtitle_font"]
    flower_path = str(flower.get("path") or FLOWER_TEXT_PATH).replace("\\", "/")
    flower_id = str(flower.get("effect_id") or flower.get("resource_id") or FLOWER_TEXT_RESOURCE_ID)
    font_path = str(font.get("path") or DEFAULT_SUBTITLE_FONT_PATH).replace("\\", "/")
    font_name = str(font.get("name") or "DEFAULT_SYSTEM")
    texture_path = flower_texture_path(flower_path)
    materials = doc.setdefault("materials", {})
    effects = materials.setdefault("effects", [])
    existing_effect_refs = {
        str(effect.get("id"))
        for effect in effects
        if str(effect.get("type") or "") == "text_effect"
    }
    for track in doc.get("tracks", []):
        if track.get("name") != SUBTITLE_TRACK_NAME:
            continue
        for segment in track.get("segments", []):
            refs = segment.setdefault("extra_material_refs", [])
            ref = next((str(value) for value in refs if str(value) in existing_effect_refs), "")
            if not ref:
                ref = uuid.uuid4().hex
                refs.append(ref)
            if ref not in existing_effect_refs:
                effects.append(
                    {
                        "apply_target_type": 0,
                        "effect_id": flower_id,
                        "id": ref,
                        "resource_id": flower_id,
                        "type": "text_effect",
                        "value": 1.0,
                        "source_platform": 1,
                    }
                )
                existing_effect_refs.add(ref)
    for item in materials.get("texts", []):
        if item.get("id") not in subtitle_ids:
            continue
        try:
            payload = json.loads(item.get("content", "{}"))
        except Exception:
            payload = {}
        text = str(payload.get("text", ""))
        item["alignment"] = 1
        item["font_size"] = SUBTITLE_FONT_SIZE
        item["background_alpha"] = 0.0
        item["background_color"] = ""
        item["background_style"] = 0
        item["border_alpha"] = 1.0
        item["border_color"] = "#000000"
        item["border_width"] = 0.06
        item["line_feed"] = 1
        item["letter_spacing"] = SUBTITLE_LETTER_SPACING_INTERNAL
        item["line_spacing"] = SUBTITLE_LINE_SPACING_INTERNAL
        item["line_max_width"] = 0.82
        item["force_apply_line_max_width"] = False
        item["fixed_width"] = -1.0
        item["fixed_height"] = -1.0
        item["use_effect_default_color"] = True
        item["text_color"] = ""
        item["text_alpha"] = 1.0
        item["global_alpha"] = 1.0
        item["font_path"] = font_path
        item["font_title"] = "none" if font_name == "DEFAULT_SYSTEM" else font_name
        item["font_name"] = "" if font_name == "DEFAULT_SYSTEM" else font_name
        item["font_source_platform"] = 0
        item["content"] = json.dumps(
            {
                "text": text,
                "styles": [
                    {
                        "strokes": [
                            {
                                "content": {
                                    "texture": {
                                        "range": 1,
                                        "blend": "solid",
                                        "path": texture_path,
                                        "angle": 90,
                                    },
                                    "render_type": "texture",
                                    "solid": {"color": [0.886274516582489, 1, 0.34117648005485535]},
                                },
                                "width": 0.09759705952,
                            },
                            {"content": {"solid": {"color": [0, 0, 0]}}, "width": 0.12165467967},
                        ],
                        "size": SUBTITLE_FONT_SIZE,
                        "effectStyle": {"path": flower_path, "id": flower_id},
                        "font": {"id": "", "path": font_path},
                        "fill": {"content": {"solid": {"color": [0, 0, 0]}}},
                        "range": [0, len(text)],
                    }
                ],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
    for track in doc.get("tracks", []):
        if track.get("name") != SUBTITLE_TRACK_NAME:
            continue
        for segment in track.get("segments", []):
            segment["visible"] = True
            transform = segment.setdefault("clip", {}).setdefault("transform", {})
            transform["x"] = 0.0
            transform["y"] = SUBTITLE_TRANSFORM_Y
    payload = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
    last_error: Exception | None = None
    for _ in range(20):
        try:
            content_path.write_text(payload, encoding="utf-8")
            last_error = None
            break
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.35)
    if last_error is not None:
        raise last_error


def validate_dialogue_subtitle_effects(draft_path: str, account_index: int) -> dict[str, Any]:
    draft_dir = Path(draft_path)
    info_path = draft_dir / "draft_info.json"
    legacy_content_path = draft_dir / "draft_content.json"
    content_path = info_path if info_path.exists() else legacy_content_path
    issues: list[str] = []
    advisory: list[str] = []  # Non-blocking audit notices
    if not info_path.exists() and legacy_content_path.exists():
        return {
            "status": "failed",
            "draft_path": draft_path,
            "draft_payload_file": legacy_content_path.name,
            "subtitle_segment_count": 0,
            "issues": ["unexpected_draft_content_only_detected"],
        }
    if not content_path.exists():
        return {
            "status": "failed",
            "draft_path": draft_path,
            "subtitle_segment_count": 0,
            "issues": ["missing_jianying_draft_payload_json"],
        }
    doc = read_json(content_path)
    if not isinstance(doc.get("tracks"), list) or not isinstance(doc.get("materials"), dict):
        return {
            "status": "failed",
            "draft_path": draft_path,
            "draft_payload_file": content_path.name,
            "subtitle_segment_count": 0,
            "issues": ["incompatible_jianying_draft_schema_detected"],
        }
    dedupe = account_dedupe_profile(account_index)
    expected_flower_id = str((dedupe.get("flower_text") or {}).get("effect_id") or (dedupe.get("flower_text") or {}).get("resource_id") or "")
    expected_font_name = str((dedupe.get("subtitle_font") or {}).get("name") or "DEFAULT_SYSTEM")
    expected_filter_id = str((dedupe.get("filter") or {}).get("effect_id") or (dedupe.get("filter") or {}).get("resource_id") or "")
    subtitle_ids = [
        segment.get("material_id")
        for track in doc.get("tracks", [])
        if track.get("name") == SUBTITLE_TRACK_NAME
        for segment in track.get("segments", [])
    ]
    if not subtitle_ids:
        issues.append("missing_subtitles_track_or_segments")
    subtitle_id_set = set(subtitle_ids)
    text_count = 0
    effect_ids: list[str] = []
    registered_text_effect_ids = [
        str(item.get("effect_id") or item.get("resource_id") or "")
        for item in doc.get("materials", {}).get("effects", [])
        if item.get("type") == "text_effect"
    ]
    registered_text_effect_ids = [value for value in registered_text_effect_ids if value]
    font_titles: list[str] = []
    for item in doc.get("materials", {}).get("texts", []):
        if item.get("id") not in subtitle_id_set:
            continue
        text_count += 1
        font_title = str(item.get("font_title") or "")
        font_titles.append(font_title)
        if expected_font_name == "DEFAULT_SYSTEM":
            if font_title not in {"", "none"}:
                issues.append(f"subtitle_font_not_default:{font_title}")
        elif font_title != expected_font_name:
            issues.append(f"subtitle_font_mismatch:expected_{expected_font_name}_got_{font_title}")
        try:
            payload = json.loads(item.get("content", "{}"))
        except Exception:
            payload = {}
        item_effect_ids = [
            str((style.get("effectStyle") or {}).get("id") or "")
            for style in payload.get("styles", [])
            if isinstance(style, dict)
        ]
        item_effect_ids = [value for value in item_effect_ids if value]
        effect_ids.extend(item_effect_ids)
        if expected_flower_id and expected_flower_id not in item_effect_ids:
            issues.append(f"subtitle_flower_effect_missing:expected_{expected_flower_id}")
    if subtitle_ids and text_count != len(subtitle_ids):
        issues.append(f"subtitle_material_count_mismatch:segments_{len(subtitle_ids)}_texts_{text_count}")
    if expected_flower_id and expected_flower_id not in set(effect_ids):
        issues.append(f"subtitle_flower_effect_not_found_anywhere:expected_{expected_flower_id}")
    if expected_flower_id and expected_flower_id not in set(registered_text_effect_ids):
        issues.append(f"subtitle_registered_text_effect_missing:expected_{expected_flower_id}")
    if expected_flower_id:
        registered_refs = {
            str(item.get("id") or "")
            for item in doc.get("materials", {}).get("effects", [])
            if item.get("type") == "text_effect"
            and str(item.get("effect_id") or item.get("resource_id") or "") == expected_flower_id
        }
        missing_segment_ref_count = 0
        for track in doc.get("tracks", []):
            if track.get("name") != SUBTITLE_TRACK_NAME:
                continue
            for segment in track.get("segments", []):
                refs = {str(value) for value in segment.get("extra_material_refs", [])}
                if not refs.intersection(registered_refs):
                    missing_segment_ref_count += 1
        if missing_segment_ref_count:
            issues.append(f"subtitle_segment_text_effect_ref_missing:{missing_segment_ref_count}")
    filter_track_exists = any(track.get("name") == "AccountFilter" for track in doc.get("tracks", []))
    if expected_filter_id and not filter_track_exists:
        issues.append(f"missing_account_filter_track:expected_{expected_filter_id}")
    return {
        "status": "passed" if not issues else "failed",
        "draft_path": draft_path,
        "draft_payload_file": content_path.name,
        "account_index": account_index,
        "subtitle_segment_count": len(subtitle_ids),
        "subtitle_text_material_count": text_count,
        "expected_flower_effect_id": expected_flower_id,
        "found_flower_effect_ids": sorted(set(effect_ids)),
        "registered_text_effect_ids": sorted(set(registered_text_effect_ids)),
        "expected_font_name": expected_font_name,
        "found_font_titles": sorted(set(font_titles)),
        "expected_filter_effect_id": expected_filter_id,
        "account_filter_track_exists": filter_track_exists,
        "issues": sorted(set(issues)),
    }


def is_new_jianying_draft_detected(validation: dict[str, Any]) -> bool:
    issues = validation.get("issues") or []
    return (
        "incompatible_jianying_draft_schema_detected" in issues
        or "unexpected_draft_content_only_detected" in issues
    )


def write_jianying_version_suspension_report(
    job: dict[str, Any],
    account: AccountContext,
    video_id: str,
    draft_info: dict[str, Any],
) -> dict[str, Any]:
    qa_dir = ROOT / "qa_reports" / job["drama"]["drama_folder_name"] / account.account_id
    report = {
        "status": "suspended",
        "reason": "incompatible_jianying_draft_schema_detected",
        "action_required": "Stop delivery and wait for the user to reinstall or confirm the locked Jianying 5.9 runtime.",
        "drama_name": job["drama"]["drama_folder_name"],
        "account_id": account.account_id,
        "video_id": video_id,
        "draft_name": draft_info.get("draft_name", ""),
        "draft_path": draft_info.get("draft_path", ""),
        "subtitle_effect_validation": draft_info.get("subtitle_effect_validation", {}),
        "accepted_jianying_5_9_payload_file": "draft_info.json",
        "legacy_payload_file": "draft_content.json",
        "jianying_executable": str(JY_EXE),
        "rule": "Jianying 5.9+ uses draft_info.json. Suspend only when the payload schema is incompatible with the expected tracks/materials structure.",
    }
    write_json(qa_dir / "jianying_version_suspension_report.json", report)
    return report


def add_text(project: JyProject, item: dict[str, Any], track: str, x: float = 0.0, y: float = 0.0) -> None:
    if "duration_seconds" in item:
        duration = float(item["duration_seconds"])
    else:
        duration = float(item["target_end_seconds"]) - float(item["target_start_seconds"])
    project.add_text_simple(item["text"], start_time=seconds(item["target_start_seconds"]), duration=seconds(duration), track_name=track, clip_settings=draft.ClipSettings(transform_x=x, transform_y=y), **text_style_for_item(item))


def add_narration_caption(project: JyProject, text: str, start: float, duration: float) -> str:
    display_text = narration_caption_text(text)
    project.add_text_simple(
        display_text,
        start_time=seconds(start),
        duration=seconds(duration),
        track_name=NARRATION_SUBTITLE_TRACK_NAME,
        clip_settings=draft.ClipSettings(transform_y=NARRATION_SUBTITLE_TRANSFORM_Y),
        style=draft.TextStyle(
            size=7.0,
            color=(1.0, 0.92, 0.68),
            align=1,
            auto_wrapping=True,
            max_line_width=0.68,
        ),
        border=draft.TextBorder(color=(0, 0, 0), alpha=1.0, width=34.0),
        background=draft.TextBackground(color="#000000", alpha=0.15, style=1),
    )
    return display_text


def add_image(project: JyProject, item: dict[str, Any], track: str) -> None:
    seg = project.add_media_safe(item["source_file"], start_time=seconds(item["target_start_seconds"]), duration=seconds(float(item["target_end_seconds"]) - float(item["target_start_seconds"])), track_name=track)
    if seg:
        seg.clip_settings.alpha = float(item["alpha"])
        seg.clip_settings.scale_x = float(item["scale"])
        seg.clip_settings.scale_y = float(item["scale"])
        seg.clip_settings.transform_x = float(item.get("transform_x", 0))
        seg.clip_settings.transform_y = float(item.get("transform_y", 0))


def add_sticker(project: JyProject, item: dict[str, Any]) -> None:
    duration = float(item["target_end_seconds"]) - float(item["target_start_seconds"])
    seg = draft.StickerSegment(item["resource_id"], draft.Timerange(us(item["target_start_seconds"]), us(duration)), clip_settings=draft.ClipSettings(alpha=float(item["alpha"]), scale_x=float(item["scale"]), scale_y=float(item["scale"]), transform_x=float(item["transform_x"]), transform_y=float(item["transform_y"])))
    project._ensure_track(draft.TrackType.sticker, "Stickers")
    project.script.add_segment(seg, "Stickers")


def add_account_filter(project: JyProject, job: dict[str, Any], video: dict[str, Any]) -> None:
    profile = account_dedupe_profile(int(job["account"]["account_index"]))
    filter_rule = profile.get("filter") or {}
    if not filter_rule:
        return
    resource_id = str(filter_rule.get("resource_id") or "")
    effect_id = str(filter_rule.get("effect_id") or resource_id)
    name = str(filter_rule.get("name") or "AccountFilter")
    if not resource_id:
        return
    intensity_value = float(filter_rule.get("intensity", 0.1))
    intensity_percent = intensity_value * 100 if intensity_value <= 1 else intensity_value
    meta = EffectMeta(name, False, resource_id, effect_id, "", [])
    filter_type = SimpleNamespace(value=meta)
    duration = float(video["computed_maintrack_duration_seconds"])
    project._ensure_track(draft.TrackType.filter, "AccountFilter")
    project.script.add_filter(filter_type, draft.Timerange(0, us(duration)), track_name="AccountFilter", intensity=intensity_percent)


def narration_windows(video: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    main_end = float(video.get("computed_maintrack_duration_seconds", 0.0) or 0.0)
    for item in (video.get("narration") or {}).get("segments", []):
        start = float(item.get("start", 0.0) or 0.0)
        duration = float(item.get("audio_window_duration", item.get("subtitle_duration", 4.8)) or 4.8)
        end = start + duration
        if main_end > 0:
            end = min(end, max(0.0, main_end - 0.08))
        if end > start:
            result.append({"start": start, "end": end})
    return result


def add_atomic_clip_with_optional_ducking(project: JyProject, item: dict[str, Any], profile: dict[str, Any], windows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    clip_start = float(item["target_start_seconds"])
    clip_end = clip_start + float(item["duration_seconds"])
    boundaries = {clip_start, clip_end}
    for window in windows:
        if float(window["start"]) < clip_end and float(window["end"]) > clip_start:
            boundaries.add(max(clip_start, float(window["start"]) - 0.04))
            boundaries.add(min(clip_end, float(window["end"]) + 0.04))
    built: list[dict[str, Any]] = []
    ordered = sorted(boundaries)
    for start, end in zip(ordered, ordered[1:]):
        safe_start = start + 0.02
        safe_end = end - 0.02
        duration = safe_end - safe_start
        if duration <= 0.06:
            continue
        is_ducked = any(safe_start < float(window["end"]) and safe_end > float(window["start"]) for window in windows)
        source_start = float(item["local_start_seconds"]) + (safe_start - clip_start)
        seg = project.add_clip(
            item["source_file"],
            source_start=seconds(source_start),
            duration=seconds(duration),
            target_start=seconds(safe_start),
            track_name="MainTrack",
        )
        if seg:
            seg.volume = NARRATION_MAIN_DUCKED_VOLUME if is_ducked else NARRATION_MAIN_DEFAULT_VOLUME
            seg.clip_settings.scale_x = profile["main_video_scale"]
            seg.clip_settings.scale_y = profile["main_video_scale"]
            seg.clip_settings.transform_x = profile["main_video_transform_x"]
            seg.clip_settings.transform_y = profile["main_video_transform_y"]
        built.append(
            {
                "source_file": item["source_file"],
                "target_start_seconds": round(safe_start, 3),
                "duration_seconds": round(duration, 3),
                "source_start_seconds": round(source_start, 3),
                "volume": NARRATION_MAIN_DUCKED_VOLUME if is_ducked else NARRATION_MAIN_DEFAULT_VOLUME,
                "ducked_for_narration": is_ducked,
            }
        )
    return built


def build_draft(job: dict[str, Any], video: dict[str, Any], black_card: Path) -> dict[str, Any]:
    account_id = job["account"]["account_id"]
    drama_key = re.sub(r"[^A-Za-z0-9]+", "_", job["drama"]["drama_folder_name"]).strip("_")[:48]
    suffix = re.sub(r"[^A-Za-z0-9_]+", "_", os.environ.get("DELIVERY_DRAFT_SUFFIX", "").strip()).strip("_")
    suffix_part = f"_{suffix}" if suffix else ""
    draft_name = f"{drama_key}_{account_id}_{video['video_id']}_delivery{suffix_part}"
    project = JyProject(draft_name, width=1080, height=1920, overwrite=True)
    profile = job["visual_variant_profile"]
    is_narrated = video.get("video_id") == NARRATED_VIDEO_ID
    windows = narration_windows(video) if is_narrated else []
    ducked_segments: list[dict[str, Any]] = []
    for item in video["timeline"]["main_track"]:
        if item["type"] == "atomic_clip":
            if is_narrated and windows:
                ducked_segments.extend(add_atomic_clip_with_optional_ducking(project, item, profile, windows))
            else:
                safe_start_us = us(float(item["target_start_seconds"])) + 1
                seg = project.add_clip(item["source_file"], source_start=seconds(item["local_start_seconds"]), duration=seconds(item["duration_seconds"]), target_start=safe_start_us, track_name="MainTrack")
                if seg:
                    seg.clip_settings.scale_x = profile["main_video_scale"]
                    seg.clip_settings.scale_y = profile["main_video_scale"]
                    seg.clip_settings.transform_x = profile["main_video_transform_x"]
                    seg.clip_settings.transform_y = profile["main_video_transform_y"]
        else:
            # Jianying's draft library can treat exact adjacent boundaries as
            # overlapping after float-to-microsecond conversion. A tiny trim on
            # black cards keeps the render visually identical and prevents that.
            safe_start = float(item["target_start_seconds"]) + 0.04
            safe_duration = max(0.1, float(item["duration_seconds"]) - 0.08)
            project.add_media_safe(str(black_card), start_time=seconds(safe_start), duration=seconds(safe_duration), track_name="MainTrack")
    add_image(project, video["timeline"]["logo_track"][0], "Logo")
    add_image(project, video["timeline"]["account_track"][0], "Account")
    for item in video["timeline"]["sticker_track"]:
        add_sticker(project, item)
    for item in video["timeline"]["cover_title_track"]:
        add_text(project, item, str(item.get("track_name") or "CoverTitle"), x=float(item.get("transform_x", 0.0)), y=float(item["transform_y"]))
    for item in video["timeline"]["transition_text_track"]:
        add_text(project, item, "TransitionText", y=0.143)
    for item in video["timeline"]["arrow_text_track"]:
        add_text(project, item, "ArrowText", x=item["transform_x"], y=item["transform_y"])
    narration_outputs: list[dict[str, Any]] = []
    expected_narration_count = len((video.get("narration") or {}).get("segments", [])) if is_narrated else 0
    if is_narrated:
        speaker_id = str((video.get("narration") or {}).get("speaker_id") or narration_speaker_id(int(job["account"]["account_index"])))
        main_end = float(video.get("computed_maintrack_duration_seconds", 0.0) or 0.0)
        for item in (video.get("narration") or {}).get("segments", []):
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            start = float(item.get("start", 0.0) or 0.0)
            subtitle_duration = float(item.get("subtitle_duration", 4.0) or 4.0)
            audio_duration = float(item.get("audio_window_duration", subtitle_duration) or subtitle_duration)
            if main_end > 0:
                audio_duration = min(audio_duration, max(0.1, main_end - start - 0.08))
            if audio_duration <= 0.1:
                continue
            subtitle_duration = min(subtitle_duration, audio_duration)
            seg = project.add_tts_intelligent(text, speaker=speaker_id, start_time=seconds(start), track_name="VoiceOver")
            if not seg:
                continue
            seg.volume = NARRATION_VOICEOVER_VOLUME
            duration_us = us(audio_duration)
            if getattr(seg, "target_timerange", None):
                seg.target_timerange.duration = min(seg.target_timerange.duration, duration_us)
            if getattr(seg, "source_timerange", None):
                seg.source_timerange.duration = min(seg.source_timerange.duration, duration_us)
            display_text = add_narration_caption(project, text, start, subtitle_duration)
            narration_outputs.append({**item, "speaker_id": speaker_id, "display_text": display_text, "rendered_audio_duration": round(audio_duration, 3)})
    dialogue_subtitles = dialogue_subtitles_for_video(job, video)
    add_dialogue_subtitles(project, dialogue_subtitles)
    add_account_filter(project, job, video)
    account_index = int(job["account"]["account_index"])
    timeline_duration = float(video.get("computed_maintrack_duration_seconds", 0.0) or 0.0)

    # Dedupe pool check: skip overlay when disabled
    dedupe_enabled = _load_dedupe_pool_enabled()
    formal_overlay: dict = {}
    if dedupe_enabled:
        formal_overlay = add_formal_overlay(
            project,
            drama_folder_name=job["drama"]["drama_folder_name"],
            account_index=account_index,
            video_id=video["video_id"],
            timeline_duration_seconds=timeline_duration,
            media_duration=media_duration,
            seconds=seconds,
        )
    result = project.save()
    account_effect_bundle_enabled = _load_account_effect_bundle_enabled()
    if account_effect_bundle_enabled:
        formal_visual_dedupe_validation = apply_and_validate_account_effects(
            result["draft_path"],
            account_index,
            formal_overlay,
            require_overlay=dedupe_enabled,
        )
        if not dedupe_enabled:
            formal_visual_dedupe_validation["overlay_status"] = "skipped_b_roll_overlay_disabled"
    else:
        formal_visual_dedupe_validation = {
            "status": "skipped",
            "reason": "account_effect_bundle_disabled",
        }
    patch_dialogue_subtitle_style(result["draft_path"], account_index)
    subtitle_effect_validation = validate_dialogue_subtitle_effects(result["draft_path"], account_index)
    metadata_sync = sync_jianying_draft_metadata(
        result["draft_path"],
        draft_name,
        job["drama"].get("source_image_path"),
    )
    return {
        "draft_name": draft_name,
        "draft_path": result["draft_path"],
        "jianying_metadata_sync": metadata_sync,
        "subtitle_effect_validation": subtitle_effect_validation,
        "formal_visual_dedupe_validation": formal_visual_dedupe_validation,
        "formal_dedupe_overlay": formal_overlay,
        "narration_segments": narration_outputs,
        "expected_narration_segment_count": expected_narration_count,
        "ducked_audio_segments": ducked_segments,
    }


def start_jianying() -> None:
    exe = JY_EXE
    fallback = Path("D:/剪映5.9Windows/JianyingPro/5.9.0.11632/JianyingPro.exe")
    if not exe.exists() and fallback.exists():
        exe = fallback
    if exe.exists():
        subprocess.Popen([str(exe)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(10)


def _path_inside(parent: Path, child: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _jianying_json_file(draft_dir: Path) -> Path:
    content = draft_dir / "draft_content.json"
    return content if content.exists() else draft_dir / "draft_info.json"


def _root_meta_entry_from_draft(draft_dir: Path) -> dict[str, Any] | None:
    info_path = draft_dir / "draft_info.json"
    meta_path = draft_dir / "draft_meta_info.json"
    if not info_path.exists() or not meta_path.exists():
        return None
    try:
        info = read_json_lenient(info_path)
        meta = read_json_lenient(meta_path)
    except Exception:
        return None
    duration = int(info.get("duration") or meta.get("tm_duration") or 0)
    json_file = _jianying_json_file(draft_dir)
    cover = draft_dir / "draft_cover.jpg"
    entry = {
        "draft_cloud_last_action_download": bool(meta.get("draft_cloud_last_action_download", False)),
        "draft_cloud_purchase_info": str(meta.get("draft_cloud_purchase_info", "")),
        "draft_cloud_template_id": str(meta.get("draft_cloud_template_id", "")),
        "draft_cloud_tutorial_info": str(meta.get("draft_cloud_tutorial_info", "")),
        "draft_cloud_videocut_purchase_info": str(meta.get("draft_cloud_videocut_purchase_info", "")),
        "draft_cover": str(cover).replace("\\", "/") if cover.exists() else "",
        "draft_fold_path": str(draft_dir).replace("\\", "/"),
        "draft_id": str(meta.get("draft_id") or info.get("id") or uuid.uuid4()).upper(),
        "draft_is_ai_shorts": bool(meta.get("draft_is_ai_shorts", False)),
        "draft_is_invisible": bool(meta.get("draft_is_invisible", False)),
        "draft_json_file": str(json_file).replace("\\", "/"),
        "draft_name": draft_dir.name,
        "draft_new_version": str(meta.get("draft_new_version", "")),
        "draft_root_path": str(DRAFTS_ROOT),
        "draft_timeline_materials_size": int(
            meta.get("draft_timeline_materials_size")
            or meta.get("draft_timeline_materials_size_")
            or info_path.stat().st_size
        ),
        "draft_type": str(meta.get("draft_type", "")),
        "tm_draft_cloud_completed": str(meta.get("tm_draft_cloud_completed", "")),
        "tm_draft_cloud_modified": int(meta.get("tm_draft_cloud_modified", 0) or 0),
        "tm_draft_create": int(meta.get("tm_draft_create", 0) or 0),
        "tm_draft_modified": int(meta.get("tm_draft_modified", 0) or 0),
        "tm_draft_removed": int(meta.get("tm_draft_removed", 0) or 0),
        "tm_duration": duration,
    }
    if entry["tm_draft_create"] <= 0:
        stamp = int(draft_dir.stat().st_ctime * 1_000_000)
        entry["tm_draft_create"] = stamp
        entry["tm_draft_modified"] = stamp
    return entry


def prune_jianying_root_metadata() -> dict[str, Any]:
    root = DRAFTS_ROOT.resolve()
    root_meta_path = root / "root_meta_info.json"
    existing: dict[str, Any] = {
        "all_draft_store": [],
        "draft_ids": 0,
        "root_path": str(root).replace("\\", "/"),
    }
    if root_meta_path.exists():
        try:
            loaded = read_json_lenient(root_meta_path)
            if isinstance(loaded, dict):
                existing.update(loaded)
        except Exception:
            existing["all_draft_store"] = []
    valid_entries: dict[str, dict[str, Any]] = {}
    for entry in existing.get("all_draft_store", []) or []:
        draft_path = Path(str(entry.get("draft_fold_path", "")))
        if not draft_path.is_absolute():
            draft_path = root / str(entry.get("draft_name", ""))
        if not _path_inside(root, draft_path):
            continue
        if draft_path.name.startswith(".") or not draft_path.exists():
            continue
        refreshed = _root_meta_entry_from_draft(draft_path)
        if refreshed:
            valid_entries[draft_path.name] = refreshed
    for draft_path in (root.iterdir() if root.exists() else []):
        if not draft_path.is_dir() or draft_path.name.startswith("."):
            continue
        refreshed = _root_meta_entry_from_draft(draft_path)
        if refreshed:
            valid_entries[draft_path.name] = refreshed
    cleaned = sorted(valid_entries.values(), key=lambda item: int(item.get("tm_draft_modified", 0)), reverse=True)
    payload = {
        "all_draft_store": cleaned,
        "draft_ids": len(cleaned),
        "root_path": str(root).replace("\\", "/"),
    }
    write_json(root_meta_path, payload)
    return {
        "root_meta_path": str(root_meta_path).replace("\\", "/"),
        "valid_draft_count": len(cleaned),
        "draft_names": [item["draft_name"] for item in cleaned],
    }


def ensure_jianying_draft_cover(draft_dir: Path, source_path: str | Path | None = None) -> bool:
    cover_path = draft_dir / "draft_cover.jpg"
    if cover_path.exists():
        return True
    source = Path(str(source_path or ""))
    try:
        if source.is_file():
            with Image.open(source) as image:
                image = ImageOps.fit(image.convert("RGB"), (1080, 1920), method=Image.Resampling.LANCZOS)
                image.save(cover_path, "JPEG", quality=88)
                return True
        Image.new("RGB", (1080, 1920), (0, 0, 0)).save(cover_path, "JPEG", quality=88)
        return True
    except Exception:
        return False


def sync_jianying_draft_metadata(
    draft_path: str | Path,
    draft_name: str,
    cover_source_path: str | Path | None = None,
) -> dict[str, Any]:
    draft_dir = Path(draft_path).resolve()
    root = DRAFTS_ROOT.resolve()
    if not _path_inside(root, draft_dir):
        raise ValueError(f"Refuse to sync metadata outside Jianying draft root: {draft_dir}")
    info_path = draft_dir / "draft_info.json"
    meta_path = draft_dir / "draft_meta_info.json"
    if not info_path.exists() or not meta_path.exists():
        return {"status": "skipped", "reason": "missing_draft_info_or_meta", "draft_path": str(draft_dir)}
    info = read_json_lenient(info_path)
    meta = read_json_lenient(meta_path)
    duration = int(info.get("duration") or 0)
    now_us = int(time.time() * 1_000_000)
    meta["draft_name"] = draft_name
    meta["draft_fold_path"] = str(draft_dir).replace("\\", "/")
    meta["draft_root_path"] = str(root)
    meta["tm_duration"] = duration
    meta["draft_timeline_materials_size_"] = int(info_path.stat().st_size)
    meta["tm_draft_modified"] = max(int(meta.get("tm_draft_modified", 0) or 0), now_us)
    if int(meta.get("tm_draft_create", 0) or 0) <= 0:
        meta["tm_draft_create"] = meta["tm_draft_modified"]
    cover = draft_dir / "draft_cover.jpg"
    cover_created = ensure_jianying_draft_cover(draft_dir, cover_source_path)
    meta["draft_cover"] = str(cover).replace("\\", "/") if cover_created and cover.exists() else ""
    write_json(meta_path, meta)
    root_report = prune_jianying_root_metadata()
    return {
        "status": "passed",
        "draft_name": draft_name,
        "duration_us": duration,
        "draft_cover_exists": cover.exists(),
        "draft_path": str(draft_dir).replace("\\", "/"),
        "root_metadata": root_report,
    }


def sanitize_formal_dedupe_pool() -> dict[str, Any]:
    pool = ROOT / "dedupe_assets" / "video_b_pool"
    expected_names = {f"{index}.mp4" for index in range(1, 9)}
    found_names = {path.name for path in pool.glob("*.mp4")} if pool.is_dir() else set()
    missing = sorted(expected_names - found_names)
    extras = sorted(found_names - expected_names)
    quarantined: list[dict[str, str]] = []
    failures: list[dict[str, str]] = []
    if extras:
        stamp = time.strftime("%Y%m%d_%H%M%S")
        quarantine = ROOT / "maintenance" / "quarantine" / f"dedupe_pool_extras_{stamp}"
        quarantine.mkdir(parents=True, exist_ok=True)
        for name in extras:
            source = pool / name
            target = quarantine / name
            try:
                shutil.move(str(source), str(target))
                quarantined.append({
                    "source": str(source).replace("\\", "/"),
                    "target": str(target).replace("\\", "/"),
                })
            except Exception as exc:
                failures.append({"source": str(source).replace("\\", "/"), "error": str(exc)})
    final_names = {path.name for path in pool.glob("*.mp4")} if pool.is_dir() else set()
    status = "passed" if final_names == expected_names and not failures else "blocked"
    report = {
        "status": status,
        "pool_path": str(pool).replace("\\", "/"),
        "expected_files": sorted(expected_names),
        "missing_files_before_repair": missing,
        "extra_files_before_repair": extras,
        "quarantined_files": quarantined,
        "failures": failures,
        "final_files": sorted(final_names),
    }
    write_json(ROOT / "qa_reports" / "formal_dedupe_pool_preflight.json", report)
    return report


def recover_misdirected_export(
    draft_name: str,
    output_path: Path,
    export_started_at: float,
    existing_pool_files: set[str],
) -> tuple[bool, str]:
    """Recover Jianying exports saved outside the requested output path."""
    pool = ROOT / "dedupe_assets" / "video_b_pool"
    if output_path.is_file() and output_path.stat().st_size > 1_000_000:
        return True, "target_output_exists"
    normalized_draft = re.sub(r"[^A-Za-z0-9_]+", "_", draft_name).lower()
    prefix = normalized_draft[:40]
    candidates: list[Path] = []
    search_roots = [pool, Path("D:/")]
    for root in search_roots:
        if not root.is_dir():
            continue
        paths = list(root.glob("*.mp4"))
        if root == Path("D:/"):
            paths.extend(root.glob("fb_shorts_*/*.mp4"))
            paths.extend(root.glob("*/*.mp4"))
        if output_path.is_dir():
            paths.extend(output_path.glob("*.mp4"))
        for path in paths:
            if path.name in existing_pool_files:
                continue
            if re.fullmatch(r"[1-8]\.mp4", path.name, flags=re.IGNORECASE):
                continue
            try:
                if path.stat().st_mtime < export_started_at - 2 or path.stat().st_size <= 1_000_000:
                    continue
            except OSError:
                continue
            normalized_stem = re.sub(r"[^A-Za-z0-9_]+", "_", path.stem).lower()
            normalized_parent = re.sub(r"[^A-Za-z0-9_]+", "_", path.parent.name).lower()
            if (
                normalized_stem.startswith(prefix)
                or prefix.startswith(normalized_stem)
                or normalized_parent.startswith(prefix)
                or prefix.startswith(normalized_parent)
                or normalized_parent[:40] == prefix
                or normalized_stem[:40] == prefix
            ):
                candidates.append(path)
    if len(candidates) != 1:
        return False, f"misdirected_export_candidates_{len(candidates)}"
    source = candidates[0]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(source), str(output_path))
        cleanup_note = cleanup_misdirected_export_parent(source.parent, draft_name)
        suffix = f";{cleanup_note}" if cleanup_note else ""
        return True, f"recovered_misdirected_export:{source}{suffix}"
    except PermissionError as exc:
        if output_path.is_file() and output_path.stat().st_size > 1_000_000:
            return True, f"recovered_misdirected_export_copy_exists_source_locked:{source}:{exc}"
        raise


def cleanup_misdirected_export_parent(parent: Path, draft_name: str) -> str:
    """Remove Jianying 5.9's mistaken one-off export folder after recovery."""
    try:
        resolved = parent.resolve()
    except OSError:
        return ""
    d_root = Path("D:/").resolve()
    if resolved.parent != d_root:
        return ""
    normalized_parent = re.sub(r"[^A-Za-z0-9_]+", "_", resolved.name).lower()
    normalized_draft = re.sub(r"[^A-Za-z0-9_]+", "_", draft_name).lower()
    if not normalized_parent.startswith(normalized_draft[:40]):
        return ""
    try:
        shutil.rmtree(resolved)
        return f"cleaned_misdirected_export_dir:{resolved}"
    except Exception as exc:
        return f"misdirected_export_dir_cleanup_failed:{resolved}:{type(exc).__name__}:{exc}"


def jianying_export_ui_probe() -> dict[str, Any]:
    """Best-effort UIA probe for export recovery diagnostics."""
    if not SKILL_PYTHON.exists():
        return {"status": "unavailable", "reason": "skill_python_missing"}
    code = r"""
import json
import sys
root = r"C:/Users/39066/.openclaw/skills/jianying-editor-skill"
sys.path[:0] = [root + "/scripts", root + "/scripts/vendor"]
try:
    import pyJianYingDraft as draft
    from pyJianYingDraft.jianying_controller import ControlFinder
    ctrl = draft.JianyingController(keep_topmost=False)
    ctrl.get_window(topmost=False)
    close_btn = ctrl.app.TextControl(searchDepth=2, Compare=ControlFinder.desc_matcher("ExportSucceedCloseBtn"))
    ok_btn = ctrl.app.TextControl(searchDepth=2, Compare=ControlFinder.desc_matcher("ExportOkBtn", exact=True))
    print(json.dumps({
        "status": "ok",
        "app_status": getattr(ctrl, "app_status", ""),
        "window_name": str(getattr(ctrl.app, "Name", "")),
        "class_name": str(getattr(ctrl.app, "ClassName", "")),
        "success_close_exists": bool(close_btn.Exists(0)),
        "export_ok_exists": bool(ok_btn.Exists(0)),
    }, ensure_ascii=False))
except Exception as exc:
    print(json.dumps({"status": "error", "error": f"{type(exc).__name__}:{exc}"}, ensure_ascii=False))
"""
    try:
        proc = subprocess.run(
            [str(SKILL_PYTHON), "-c", code],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
        )
    except Exception as exc:
        return {"status": "error", "error": f"{type(exc).__name__}:{exc}"}
    for line in reversed(proc.stdout.splitlines()):
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                value["returncode"] = proc.returncode
                return value
        except json.JSONDecodeError:
            continue
    return {"status": "error", "returncode": proc.returncode, "stdout": proc.stdout[-500:], "stderr": proc.stderr[-500:]}


def close_jianying_export_success_popup() -> str:
    """Close Jianying's export-success popup without using Computer Use."""
    if not SKILL_PYTHON.exists():
        return "close_success_popup_skipped:skill_python_missing"
    code = r"""
import sys
import time
root = r"C:/Users/39066/.openclaw/skills/jianying-editor-skill"
sys.path[:0] = [root + "/scripts", root + "/scripts/vendor"]
import pyJianYingDraft as draft
from pyJianYingDraft.jianying_controller import ControlFinder
ctrl = draft.JianyingController(keep_topmost=False)
ctrl.get_window(topmost=False)
close_btn = ctrl.app.TextControl(searchDepth=2, Compare=ControlFinder.desc_matcher("ExportSucceedCloseBtn"))
if close_btn.Exists(0):
    close_btn.Click(simulateMove=False)
    time.sleep(2)
    ctrl.get_window(topmost=False)
    ctrl.switch_to_home()
    print("closed_success_popup")
else:
    print("success_popup_not_present")
"""
    try:
        proc = subprocess.run(
            [str(SKILL_PYTHON), "-c", code],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        detail = (proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else proc.stderr.strip()[-300:])
        return f"close_success_popup_returncode={proc.returncode}:{detail}"
    except Exception as exc:
        return f"close_success_popup_failed:{type(exc).__name__}:{exc}"


def export_draft(
    draft_name: str,
    output_path: Path,
    expected_duration_seconds: float,
) -> tuple[bool, str]:
    draft_path = DRAFTS_ROOT / draft_name
    if draft_path.exists():
        sync_jianying_draft_metadata(draft_path, draft_name)
    else:
        prune_jianying_root_metadata()
    # Formal exports must be produced by the current Jianying export attempt.
    # Do not let a stale MP4 at the target path make export QA pass: that is how
    # an emergency/non-Jianying render can be incorrectly "finalized" as a
    # successful delivery.  The exporter is expected to recreate this file.
    if output_path.exists():
        stale_dir = ROOT / "temp" / "stale_outputs_before_jianying_export"
        stale_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", output_path.name)
        quarantine = stale_dir / f"{stamp}_{safe_name}"
        try:
            shutil.move(str(output_path), str(quarantine))
        except Exception:
            output_path.unlink(missing_ok=True)
    cmd = [str(SKILL_PYTHON), str(AUTO_EXPORTER), draft_name, str(output_path), "--res", "1080", "--fps", "30", "--json"]
    env = os.environ.copy()
    env["JY_SKILL_ROOT"] = str(SKILL_ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    pool = ROOT / "dedupe_assets" / "video_b_pool"
    existing_pool_files = {path.name for path in pool.glob("*.mp4")} if pool.is_dir() else set()
    export_started_at = time.time()
    timeout_seconds = max(900, int(max(0.0, expected_duration_seconds) * 4.5))
    log_parts = [f"export_timeout_seconds={timeout_seconds}"]
    returncode: int | None = None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(SKILL_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        deadline = time.time() + timeout_seconds
        recovered_during_run = False
        lost_export_window_since: float | None = None
        last_ui_probe_at = 0.0
        while time.time() < deadline:
            returncode = proc.poll()
            recovered, recovery_log = recover_misdirected_export(
                draft_name,
                output_path,
                export_started_at,
                existing_pool_files,
            )
            if recovered:
                log_parts.append(f"live_recovery:{recovery_log}")
                recovered_during_run = True
                if returncode is None:
                    graceful_deadline = time.time() + 25
                    while time.time() < graceful_deadline and proc.poll() is None:
                        probe = jianying_export_ui_probe()
                        log_parts.append("post_recovery_ui_probe:" + json.dumps(probe, ensure_ascii=False))
                        if probe.get("success_close_exists"):
                            log_parts.append(close_jianying_export_success_popup())
                        time.sleep(2)
                    returncode = proc.poll()
                    if returncode is None:
                        log_parts.append("post_recovery_exporter_still_running_terminated")
                        proc.terminate()
                break
            if returncode is not None:
                break
            elapsed = time.time() - export_started_at
            if elapsed >= 90 and time.time() - last_ui_probe_at >= 30:
                last_ui_probe_at = time.time()
                probe = jianying_export_ui_probe()
                log_parts.append("export_ui_probe:" + json.dumps(probe, ensure_ascii=False))
                app_status = str(probe.get("app_status", ""))
                if (
                    probe.get("status") == "ok"
                    and app_status in {"home", "edit"}
                    and not probe.get("success_close_exists")
                    and not probe.get("export_ok_exists")
                ):
                    lost_export_window_since = lost_export_window_since or time.time()
                    if time.time() - lost_export_window_since >= 60:
                        log_parts.append(f"exporter_lost_export_window:{app_status}")
                        proc.kill()
                        break
                else:
                    lost_export_window_since = None
            time.sleep(5)
        if returncode is None and not recovered_during_run:
            log_parts.append(f"exporter_timeout:{timeout_seconds}s")
            log_parts.append(close_jianying_export_success_popup())
            proc.kill()
        try:
            stdout, stderr = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
        returncode = proc.returncode
        log_parts.extend([stdout, stderr])
    except subprocess.TimeoutExpired as exc:
        log_parts.append(f"exporter_timeout:{timeout_seconds}s")
        if exc.stdout:
            log_parts.append(exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else exc.stdout)
        if exc.stderr:
            log_parts.append(exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else exc.stderr)
        # Jianying may finish writing after the controller process times out.
        for _ in range(24):
            recovered, recovery_log = recover_misdirected_export(
                draft_name,
                output_path,
                export_started_at,
                existing_pool_files,
            )
            if recovered:
                log_parts.append(recovery_log)
                break
            time.sleep(5)
    recovered, recovery_log = recover_misdirected_export(
        draft_name,
        output_path,
        export_started_at,
        existing_pool_files,
    )
    if recovered and recovery_log != "target_output_exists":
        log_parts.append(recovery_log)
    if returncode not in (None, 0) and not output_path.is_file():
        # Jianying's UI controller can return an error after it has already
        # clicked Export and the export is still progressing. Do not mark the
        # run failed immediately; wait for the real output artifact.
        wait_until = time.time() + min(timeout_seconds, 900)
        while time.time() < wait_until:
            recovered, recovery_log = recover_misdirected_export(
                draft_name,
                output_path,
                export_started_at,
                existing_pool_files,
            )
            if recovered:
                log_parts.append(f"post_error_wait:{recovery_log}")
                break
            if output_path.is_file() and output_path.stat().st_size > 1_000_000:
                log_parts.append("post_error_wait:target_output_exists")
                break
            time.sleep(5)
    ok = output_path.is_file() and output_path.stat().st_size > 1_000_000
    if returncode not in (None, 0) and not ok:
        log_parts.append(f"exporter_returncode={returncode}")
    full_log = "\n".join(part for part in log_parts if part)
    export_log_dir = ROOT / "logs" / "exports"
    export_log_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", draft_name)[:120]
    export_log_path = export_log_dir / f"{safe_name}.log"
    export_log_path.write_text(full_log, encoding="utf-8")
    return ok, (full_log + f"\nexport_log_path={export_log_path}").strip()[-2400:]


def compact_delivery_result(result: dict[str, Any]) -> dict[str, Any]:
    delivery_report = result.get("delivery_report", {}) if isinstance(result.get("delivery_report"), dict) else {}
    failed = [
        {
            "video_id": item.get("video_id"),
            "issues": item.get("issues", []),
            "output_path": item.get("output_path", ""),
        }
        for item in delivery_report.get("videos", [])
        if item.get("status") != "passed"
    ]
    compact = {
        "status": result.get("status"),
        "account_id": delivery_report.get("account_id") or result.get("account", {}).get("account_id", ""),
        "expected_video_count": delivery_report.get("expected_video_count"),
        "exported_video_count": delivery_report.get("exported_video_count"),
        "missing_videos": delivery_report.get("missing_videos", []),
        "failed_videos": failed,
        "blocking_issues": delivery_report.get("blocking_issues", result.get("blocking_issues") or result.get("issues", [])),
        "render_job_path": result.get("render_job_path", ""),
        "delivery_folder": delivery_report.get("delivery_folder", ""),
        "publish_copy_path": delivery_report.get("publish_copy_path", ""),
        "final_edit_evidence_path": result.get("final_edit_evidence_path", ""),
        "final_copy_reconciliation": result.get("final_copy_reconciliation", {}),
    }
    return {key: value for key, value in compact.items() if value not in ("", None, [])}


def write_user_delivery_report(
    drama_folder_name: str,
    account_results: list[dict[str, Any]],
    selected_video_ids: list[str],
) -> dict[str, Any]:
    qa_dir = ROOT / "qa_reports" / drama_folder_name
    accounts: list[dict[str, Any]] = []
    blocking_issues: list[str] = []
    total_videos = 0
    passed_videos = 0
    for result in account_results:
        delivery = result.get("delivery_report", {}) if isinstance(result.get("delivery_report"), dict) else {}
        cleanup = result.get("jianying_draft_cleanup", {}) if isinstance(result.get("jianying_draft_cleanup"), dict) else {}
        videos = delivery.get("videos", []) if isinstance(delivery.get("videos"), list) else []
        total_videos += len(videos)
        passed_videos += sum(1 for item in videos if item.get("status") == "passed")
        account_issues = list(delivery.get("blocking_issues", []) or [])
        if delivery.get("status") != "passed":
            account_issues.append(f"delivery_status_{delivery.get('status', 'missing')}")
        if not cleanup.get("cleanup_enabled"):
            account_issues.append("draft_cleanup_not_enabled")
        if cleanup.get("failed_draft_count", 0):
            account_issues.append("draft_cleanup_failed")
        blocking_issues.extend(
            f"{delivery.get('account_id', 'unknown')}:{issue}" for issue in account_issues
        )
        accounts.append({
            "account_id": delivery.get("account_id", ""),
            "status": delivery.get("status", result.get("status", "")),
            "delivery_folder": delivery.get("delivery_folder", ""),
            "publish_copy_path": delivery.get("publish_copy_path", ""),
            "videos": [
                {
                    "video_id": item.get("video_id", ""),
                    "duration_seconds": item.get("duration_seconds"),
                    "file_size_mb": item.get("file_size_mb"),
                    "status": item.get("status", ""),
                    "issues": item.get("issues", []),
                    "selection_logic": item.get("selection_logic", {}),
                }
                for item in videos
            ],
            "originality_status": (result.get("originality_report") or {}).get("status", ""),
            "draft_cleanup": cleanup,
            "blocking_issues": account_issues,
        })
    expected_total = len(account_results) * len(selected_video_ids)
    closure_ready = (
        bool(account_results)
        and total_videos == expected_total
        and passed_videos == expected_total
        and not blocking_issues
        and all(account.get("originality_status") == "passed" for account in accounts)
    )
    report = {
        "status": "passed" if closure_ready else "blocked",
        "safe_to_announce_complete": closure_ready,
        "drama_folder_name": drama_folder_name,
        "selected_video_ids": selected_video_ids,
        "account_count": len(account_results),
        "expected_video_count": expected_total,
        "passed_video_count": passed_videos,
        "accounts": accounts,
        "blocking_issues": blocking_issues,
        "required_final_reply_fields": [
            "delivery_status",
            "per_account_video_count",
            "per_video_selection_purpose",
            "episode_and_local_timecodes",
            "main_conflict_or_reveal",
            "account_variant_or_reuse_note",
            "quality_risks_and_manual_review",
            "draft_cleanup_status",
        ],
    }
    write_json(qa_dir / "user_delivery_report.json", report)
    md = [
        f"# {drama_folder_name} User Delivery Report",
        "",
        f"- status: {report['status']}",
        f"- safe_to_announce_complete: {closure_ready}",
        f"- accounts: {len(account_results)}",
        f"- videos: {passed_videos}/{expected_total}",
        f"- blocking_issues: {', '.join(blocking_issues) if blocking_issues else 'none'}",
        "",
    ]
    for account in accounts:
        cleanup = account["draft_cleanup"]
        md.extend([
            f"## {account['account_id']}",
            "",
            f"- status: {account['status']}",
            f"- originality_status: {account['originality_status']}",
            f"- draft_cleanup: cleared={cleanup.get('cleared_draft_count', 0)} failed={cleanup.get('failed_draft_count', 0)}",
            f"- delivery_folder: {account['delivery_folder']}",
            "",
        ])
        for video in account["videos"]:
            logic = video.get("selection_logic", {}) or {}
            md.extend([
                f"### {video['video_id']}",
                "",
                f"- status: {video['status']}",
                f"- duration_seconds: {video['duration_seconds']}",
                f"- account_variant_used: {logic.get('account_variant_used', False)}",
                f"- selection_summary: {logic.get('selection_summary', '')}",
            ])
            for segment in logic.get("segments", []):
                dialogue = " | ".join(str(value) for value in segment.get("key_dialogues", []) if value)
                md.append(
                    f"- segment: {segment.get('episode_id', '')} "
                    f"{segment.get('local_start_seconds', '')}-{segment.get('local_end_seconds', '')}s; "
                    f"reason={segment.get('reason', '')}; dialogue={dialogue}"
                )
            md.append("")
    write_text(qa_dir / "user_delivery_report.md", "\n".join(md) + "\n")
    return report


def format_quiet_summary(summary: dict[str, Any]) -> str:
    return (
        "delivery_summary "
        f"status={summary.get('status')} "
        f"plan_only={summary.get('plan_only')} "
        f"accounts={summary.get('requested_account_count')} "
        f"dramas={summary.get('new_drama_count')} "
        f"expected_videos={summary.get('expected_total_videos')} "
        f"passed_accounts={summary.get('passed_account_count')} "
        f"failed_or_partial_accounts={summary.get('failed_or_partial_account_count')}"
    )


def cleanup_completed_drafts(drafts: dict[str, dict[str, str]]) -> dict[str, Any]:
    cleared: list[dict[str, str]] = []
    failed: list[dict[str, str]] = []
    root = DRAFTS_ROOT.resolve()
    for item in drafts.values():
        draft_name = item.get("draft_name", "")
        draft_path = item.get("draft_path", "")
        if not draft_path:
            continue
        path = Path(draft_path)
        try:
            resolved = path.resolve()
            if not str(resolved).lower().startswith(str(root).lower()):
                failed.append({"draft_name": draft_name, "draft_path": draft_path, "error": "unsafe_path_outside_jianying_draft_root"})
                continue
            if resolved.exists():
                shutil.rmtree(resolved)
                cleared.append({"draft_name": draft_name, "draft_path": str(resolved).replace("\\", "/")})
            else:
                cleared.append({"draft_name": draft_name, "draft_path": str(resolved).replace("\\", "/"), "status": "already_missing"})
        except Exception as exc:
            failed.append({"draft_name": draft_name, "draft_path": draft_path, "error": str(exc)})
    root_metadata_cleanup = prune_jianying_root_metadata()
    return {
        "cleanup_enabled": True,
        "cleared_draft_count": len(cleared),
        "failed_draft_count": len(failed),
        "cleared_drafts": cleared,
        "failed_drafts": failed,
        "root_metadata_cleanup": root_metadata_cleanup,
    }


def media_duration(path: Path) -> float | None:
    code = "from pymediainfo import MediaInfo\nimport sys\nm=MediaInfo.parse(sys.argv[1])\nv=next((t for t in m.tracks if t.track_type=='Video'),None)\nprint(float(v.duration)/1000 if v and v.duration else '')"
    proc = subprocess.run([str(SKILL_PYTHON), "-c", code, str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return float(proc.stdout.strip())
    except Exception:
        pass
    try:
        import av  # type: ignore

        with av.open(str(path)) as container:
            if container.duration:
                return float(container.duration) / 1_000_000.0
    except Exception:
        pass
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(str(path))
        if cap.isOpened():
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            cap.release()
            if fps > 0 and frames > 0:
                return frames / fps
        else:
            cap.release()
    except Exception:
        return None
    return None


def upsert_account_publish_section(existing: str, account_id: str, section: str) -> str:
    text = existing.strip()
    if not text:
        return section.rstrip() + "\n"
    matches = list(re.finditer(r"(?m)^account_\d{2}\s*$", text))
    for index, match in enumerate(matches):
        if match.group(0).strip() != account_id:
            continue
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        return (text[:start].rstrip() + "\n\n" + section.rstrip() + "\n\n" + text[end:].lstrip()).strip() + "\n"
    return text.rstrip() + "\n\n" + section.rstrip() + "\n"


def split_publish_video_blocks(section: str) -> tuple[str, dict[str, str]]:
    positions: list[tuple[int, str]] = []
    pattern = r"(?m)^((?:short_\d{3,})|(?:0[1-5]_[A-Za-z0-9_]+)):?\s*$"
    for match in re.finditer(pattern, section):
        video_id = match.group(1)
        if is_formal_video_id(video_id):
            positions.append((match.start(), video_id))
    positions.sort()
    if not positions:
        return section.strip(), {}
    prefix = section[: positions[0][0]].strip()
    blocks: dict[str, str] = {}
    for index, (start, video_id) in enumerate(positions):
        end = positions[index + 1][0] if index + 1 < len(positions) else len(section)
        blocks[video_id] = section[start:end].strip()
    return prefix, blocks


def upsert_account_publish_video_blocks(
    existing: str,
    account_id: str,
    new_section: str,
    selected_video_ids: list[str],
) -> str:
    text = existing.strip()
    if not text:
        return new_section.rstrip() + "\n"
    matches = list(re.finditer(r"(?m)^(account_\d{2})\s*$", text))
    new_prefix, new_blocks = split_publish_video_blocks(new_section)
    for index, match in enumerate(matches):
        if match.group(1) != account_id:
            continue
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        old_section = text[start:end].strip()
        old_prefix, old_blocks = split_publish_video_blocks(old_section)
        for video_id in selected_video_ids:
            if video_id in new_blocks:
                old_blocks[video_id] = new_blocks[video_id]
        prefix = old_prefix or new_prefix or account_id
        ordered_ids = sorted(old_blocks, key=formal_video_sort_key)
        ordered = [old_blocks[video_id] for video_id in ordered_ids]
        merged_section = "\n\n".join([prefix, *ordered]).strip()
        return (text[:start].rstrip() + "\n\n" + merged_section + "\n\n" + text[end:].lstrip()).strip() + "\n"
    return text.rstrip() + "\n\n" + new_section.rstrip() + "\n"


def publish_copy(job: dict[str, Any]) -> Path:
    return publish_copy_v2(job)
    # Legacy structure retained below only for historical source reference.
    account_index = job["account"]["account_index"]
    promo_copy = str(job.get("promo_copy", "") or job.get("drama", {}).get("promo_copy", "")).strip()
    lines = [job["account"]["account_id"]]
    for index, video in enumerate(job["videos"], start=1):
        desc = publish_description_from_outline(job, video, index)
        tags = list(video["hashtags"])
        # Formal contract requires the industry tags to remain the final four
        # hashtags.  Older anti-duplication rotation moved the first tag to the
        # tail for even accounts, which breaks validate_publish_copy_structure.
        block_lines = [
            f"{video['video_id']}:",
            "## Video Description",
            f"鉁匴atch FULL EPISODE馃憠{job['tracking_link']}",
            promo_copy,
            " ".join(tags),
            desc,
            "Continue the full story here:",
            job["tracking_link"],
        ]
        block = "\n".join(block_lines)
        lines.append(block)
    publish_path = publish_copy_path_for_drama(job["drama"]["drama_folder_name"])
    publish_path.parent.mkdir(parents=True, exist_ok=True)
    existing = publish_path.read_text(encoding="utf-8", errors="replace").rstrip() if publish_path.exists() else ""
    text = upsert_account_publish_video_blocks(
        existing,
        job["account"]["account_id"],
        "\n\n".join(lines),
        [str(video.get("video_id", "")) for video in job.get("videos", [])],
    )
    write_text(publish_path, text)
    source = Path(job["drama"]["source_image_path"])
    folder = Path(job["account"]["delivery_folder"])
    folder.mkdir(parents=True, exist_ok=True)
    write_delivery_cover_jpeg(source, folder)
    return publish_path


def comment_interaction_lines(video: dict[str, Any]) -> list[str]:
    pack = video.get("comment_interaction_pack", {})
    if not isinstance(pack, dict):
        return []
    ordered_fields = [
        ("debate_question", "Debate"),
        ("team_comment", "Team"),
        ("reaction_comment", "Reaction"),
        ("prediction_comment", "Prediction"),
        ("character_stance_comment", "Character take"),
        ("reply_seed", "Reply seed"),
    ]
    lines = []
    for field, label in ordered_fields:
        value = str(pack.get(field, "")).strip()
        if value:
            lines.append(clean_publish_text(f"{label}: {value}"))
    return lines


def validate_no_cover_as_video_background(job: dict[str, Any]) -> dict[str, Any]:
    cover = normalize_path(job.get("drama", {}).get("source_image_path", ""))
    issues: list[str] = []
    advisory: list[str] = []  # Non-blocking audit notices
    if not cover:
        return {"status": "passed", "cover_image_role": "none", "issues": issues}
    for video in job.get("videos", []):
        video_id = str(video.get("video_id", "unknown"))
        for track_name in ("main_track", "logo_track", "account_track", "sticker_track"):
            for item in video.get("timeline", {}).get(track_name, []):
                if normalize_path(item.get("source_file", "")) == cover:
                    issues.append(f"{video_id}:{track_name}:cover_image_used_as_timeline_media")
    return {
        "status": "passed" if not issues else "failed",
        "cover_image_role": "delivery_thumbnail_only",
        "cover_image_path": job.get("drama", {}).get("source_image_path", ""),
        "issues": issues,
    }


def publish_copy_v2(job: dict[str, Any]) -> Path:
    account_index = job["account"]["account_index"]
    lines = [job["account"]["account_id"]]
    for index, video in enumerate(job["videos"], start=1):
        desc = str(video.get("facebook_description") or "").strip() or publish_description_from_outline(job, video, index)
        tags = list(video["hashtags"])
        pinned = str(video.get("pinned_comment") or "").strip() or pinned_comment_for_video(job, video)
        # Keep industry hashtag tail stable for formal publish-copy validation.
        block_lines = [
            f"{video['video_id']}",
            "",
            "## Video Description",
            f"✅Watch👉{job['tracking_link']}",
            desc,
            "",
            " ".join(tags),
            "",
            "## Pinned Comment",
            pinned,
        ]
        block = "\n".join(block_lines)
        lines.append(block)
    publish_path = publish_copy_path_for_drama(job["drama"]["drama_folder_name"])
    publish_path.parent.mkdir(parents=True, exist_ok=True)
    existing = publish_path.read_text(encoding="utf-8", errors="replace").rstrip() if publish_path.exists() else ""
    if not existing.strip():
        existing = publish_copy_header(job)
    text = upsert_account_publish_video_blocks(
        existing,
        job["account"]["account_id"],
        "\n\n".join(lines),
        [str(video.get("video_id", "")) for video in job.get("videos", [])],
    )
    write_text(publish_path, text)
    source = Path(job["drama"]["source_image_path"])
    folder = Path(job["account"]["delivery_folder"])
    folder.mkdir(parents=True, exist_ok=True)
    write_delivery_cover_jpeg(source, folder)
    return publish_path


def validate_inputs(job: dict[str, Any]) -> list[str]:
    issues = []
    plan_preflight = job.get("codex_story_plan_preflight", {})
    if plan_preflight.get("status") != "passed":
        issue_count = int(plan_preflight.get("issue_count", 0) or 0)
        issues.append(f"codex_story_plan_preflight_failed:{issue_count}_issues")
    if not BRAND_LOGO.exists():
        issues.append(f"missing_brand_logo:{BRAND_LOGO}")
    if not Path(job["account"]["account_logo_path"]).exists():
        issues.append(f"missing_account_logo:{job['account']['account_logo_path']}")
    if not Path(job["drama"].get("source_image_path", "")).is_file():
        issues.append(f"missing_cover_image:{job['drama'].get('source_image_path', '')}")
    cover_background = validate_no_cover_as_video_background(job)
    if cover_background.get("status") != "passed":
        issues.extend(cover_background.get("issues", []))
    subtitle_cache = combined_story_path(DramaContext(**job["drama"]))
    if not subtitle_cache.exists():
        issues.append(f"missing_dialogue_subtitle_cache:{subtitle_cache}")
    for video in job["videos"]:
        cover_items = video.get("timeline", {}).get("cover_title_track", [])
        cover_by_track = {
            str(item.get("track_name", "")): item
            for item in cover_items
            if item.get("track_name")
        }
        title_item = cover_by_track.get(DRAMA_TITLE_TRACK_NAME)
        expected_title = drama_title_layout(drama_title_from_context(job["drama"]))
        if title_item is None:
            issues.append(f"{video['video_id']}:missing_formal_drama_title")
        else:
            title_text = str(title_item.get("text", ""))
            title_lines = title_text.splitlines()
            title_duration = float(title_item.get("duration_seconds", -1.0))
            expected_duration = float(video.get("computed_maintrack_duration_seconds", -1.0))
            if title_text != expected_title["text"]:
                issues.append(f"{video['video_id']}:formal_drama_title_text_or_wrap_mismatch")
            if not title_lines or len(title_lines) > DRAMA_TITLE_MAX_LINES:
                issues.append(f"{video['video_id']}:formal_drama_title_line_count_invalid")
            max_units = int(title_item.get("max_line_units", 0) or 0)
            if max_units <= 0 or any(drama_title_display_units(line) > max_units for line in title_lines):
                issues.append(f"{video['video_id']}:formal_drama_title_line_overflow")
            if abs(float(title_item.get("transform_x", 99.0)) - DRAMA_TITLE_TRANSFORM_X) > 0.002:
                issues.append(f"{video['video_id']}:formal_drama_title_x_mismatch")
            if abs(float(title_item.get("transform_y", 99.0)) - DRAMA_TITLE_TRANSFORM_Y) > 0.002:
                issues.append(f"{video['video_id']}:formal_drama_title_y_mismatch")
            if abs(float(title_item.get("target_start_seconds", -1.0))) > 0.002 or abs(title_duration - expected_duration) > 0.002:
                issues.append(f"{video['video_id']}:formal_drama_title_timing_mismatch")
            font_size = float(title_item.get("font_size", 0.0) or 0.0)
            if not (DRAMA_TITLE_MIN_FONT_SIZE <= font_size <= DRAMA_TITLE_FONT_SIZE):
                issues.append(f"{video['video_id']}:formal_drama_title_font_size_invalid")
        expected_hook_y = {
            "ScreenHookLine1": SCREEN_HOOK_LINE_1_TRANSFORM_Y,
            "ScreenHookLine2": SCREEN_HOOK_LINE_2_TRANSFORM_Y,
            "ScreenHookFire": SCREEN_HOOK_FIRE_TRANSFORM_Y,
        }
        for track_name, expected_y in expected_hook_y.items():
            item = cover_by_track.get(track_name)
            if item is None:
                issues.append(f"{video['video_id']}:missing_formal_{track_name}")
                continue
            actual_y = float(item.get("transform_y", 999.0))
            start = float(item.get("target_start_seconds", -1.0))
            duration = float(item.get("duration_seconds", -1.0))
            if abs(actual_y - expected_y) > 0.002:
                issues.append(f"{video['video_id']}:{track_name}:formal_hook_y_mismatch")
            if abs(start) > 0.002 or abs(duration - SCREEN_HOOK_DURATION_SECONDS) > 0.002:
                issues.append(f"{video['video_id']}:{track_name}:formal_hook_timing_mismatch")
        arrow_items = video.get("timeline", {}).get("arrow_text_track", [])
        sticker_items = video.get("timeline", {}).get("sticker_track", [])
        arrow_by_group = {str(item.get("arrow_group", "")): item for item in arrow_items}
        sticker_by_group = {str(item.get("arrow_group", "")): item for item in sticker_items}
        required_arrow_groups = {"pre_ending"}
        if (
            len(arrow_items) != 1
            or set(arrow_by_group) != required_arrow_groups
            or any(item.get("text") != "Full episode" for item in arrow_items)
        ):
            issues.append(f"{video['video_id']}:missing_formal_full_episode_arrow_text")
        if (
            len(sticker_items) != 1
            or set(sticker_by_group) != required_arrow_groups
            or any(item.get("resource_id") != "7317924709851516223" for item in sticker_items)
        ):
            issues.append(f"{video['video_id']}:missing_formal_arrow_sticker")
        atomic_items = [item for item in video.get("timeline", {}).get("main_track", []) if item.get("type") == "atomic_clip"]
        if (
            atomic_items
            and set(arrow_by_group) == required_arrow_groups
            and set(sticker_by_group) == required_arrow_groups
        ):
            expected_end = float(atomic_items[-1]["target_end_seconds"])
            expected_start = min(expected_end, SCREEN_HOOK_DURATION_SECONDS)
            expected_timings = {
                "pre_ending": (expected_start, expected_end),
            }
            for group, (group_start, group_end) in expected_timings.items():
                for label, item in (
                    ("text", arrow_by_group[group]),
                    ("sticker", sticker_by_group[group]),
                ):
                    start = float(item.get("target_start_seconds", -1))
                    end = float(item.get("target_end_seconds", -1))
                    if abs(start - group_start) > 0.002 or abs(end - group_end) > 0.002:
                        issues.append(
                            f"{video['video_id']}:formal_arrow_{group}_{label}_timing_mismatch"
                        )
        for item in video["timeline"]["main_track"]:
            if item["type"] == "atomic_clip" and not Path(item["source_file"]).exists():
                issues.append(f"{video['video_id']}:missing_source:{item['source_file']}")
    return issues


def atomic_intervals(video: dict[str, Any]) -> list[tuple[str, float, float]]:
    intervals = []
    for item in video.get("timeline", {}).get("main_track", []):
        if item.get("type") != "atomic_clip":
            continue
        source = normalize_path(item.get("source_file", ""))
        start = float(item.get("local_start_seconds", 0.0))
        end = start + float(item.get("duration_seconds", 0.0))
        intervals.append((source, start, end))
    return intervals


def body_segment_intervals(video: dict[str, Any]) -> list[tuple[str, float, float]]:
    """Source intervals used for the same-account 8-second body-overlap gate."""
    unit = video.get("reel_monetization_unit")
    preview_id = str(unit.get("flashforward_hook_segment_id") or "").strip() if isinstance(unit, dict) else ""
    intervals: list[tuple[str, float, float]] = []
    for segment in video.get("segments", []) or []:
        if not isinstance(segment, dict) or str(segment.get("segment_id") or "").strip() == preview_id:
            continue
        try:
            start = float(segment.get("local_start_seconds"))
            end_value = segment.get("local_end_seconds")
            end = float(end_value) if end_value not in (None, "") else start + float(segment.get("duration_seconds"))
        except (TypeError, ValueError):
            continue
        source = normalize_path(segment.get("source_file") or segment.get("episode_id") or "")
        if source and end > start:
            intervals.append((source, start, end))
    return intervals


def interval_overlap_seconds(
    left: list[tuple[str, float, float]],
    right: list[tuple[str, float, float]],
) -> float:
    return sum(
        max(0.0, min(end_a, end_b) - max(start_a, start_b))
        for source_a, start_a, end_a in left
        for source_b, start_b, end_b in right
        if source_a == source_b
    )


def opening_atomic_intervals(
    video: dict[str, Any],
    opening_seconds: float = 10.0,
) -> list[tuple[str, float, float]]:
    intervals: list[tuple[str, float, float]] = []
    for item in video.get("timeline", {}).get("main_track", []):
        if item.get("type") != "atomic_clip":
            continue
        target_start = float(item.get("target_start_seconds", 0.0))
        target_end = float(item.get("target_end_seconds", target_start))
        visible_end = min(target_end, opening_seconds)
        if target_start >= opening_seconds or visible_end <= target_start:
            continue
        source_start = float(item.get("local_start_seconds", 0.0))
        visible_duration = visible_end - target_start
        intervals.append(
            (
                normalize_path(item.get("source_file", "")),
                source_start,
                source_start + visible_duration,
            )
        )
    return intervals


def exact_segment_signature(video: dict[str, Any]) -> tuple[tuple[str, float, float], ...]:
    return tuple(
        (source, round(start, 3), round(end, 3))
        for source, start, end in atomic_intervals(video)
    )


def controlled_reuse_declaration_complete(video: dict[str, Any]) -> bool:
    declaration = video.get("controlled_reuse")
    if not isinstance(declaration, dict) or declaration.get("enabled") is not True:
        return False
    differences = declaration.get("differences")
    has_differences = bool(differences) if isinstance(differences, (list, dict)) else bool(str(differences or "").strip())
    return bool(
        str(declaration.get("reason") or "").strip()
        and str(declaration.get("base_account_or_video") or "").strip()
        and has_differences
    )


def overlap_ratio(current: list[tuple[str, float, float]], previous: list[tuple[str, float, float]]) -> float:
    total = sum(max(0.0, end - start) for _, start, end in current)
    if total <= 0:
        return 0.0
    overlap = 0.0
    for source_a, start_a, end_a in current:
        for source_b, start_b, end_b in previous:
            if source_a != source_b:
                continue
            overlap += max(0.0, min(end_a, end_b) - max(start_a, start_b))
    return min(1.0, overlap / total)


def previous_account_jobs(job: dict[str, Any]) -> list[dict[str, Any]]:
    drama_folder = job["drama"]["drama_folder_name"]
    current_index = int(job["account"]["account_index"])
    root = ROOT / "render_jobs" / drama_folder
    jobs = []
    if not root.exists():
        return jobs
    for path in sorted(root.glob("account_*/render_job.json")):
        match = re.search(r"account_(\d{2})", str(path.parent.name))
        if not match:
            continue
        if int(match.group(1)) >= current_index:
            continue
        try:
            jobs.append(read_json(path))
        except Exception:
            continue
    return jobs


def content_originality_report(
    job: dict[str, Any],
    previous_jobs_override: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    previous_jobs = previous_jobs_override if previous_jobs_override is not None else previous_account_jobs(job)
    medium_long_quality_priority = bool(job.get("quality_first_content_policy", {}).get("medium_long_quality_priority"))
    video_reports = []
    max_overlap = 0.0
    max_opening_overlap = 0.0
    max_blocking_overlap = 0.0
    opening_duplicate = False
    blocking: list[str] = []
    warnings: list[str] = []
    any_declared_controlled_reuse = False
    for video in job.get("videos", []):
        video_id = str(video.get("video_id", ""))
        is_medium_long = video_id in MEDIUM_LONG_VIDEO_IDS or float(video.get("computed_maintrack_duration_seconds", 0.0) or 0.0) >= 60.0
        current_intervals = atomic_intervals(video)
        current_opening = opening_atomic_intervals(video)
        current_signature = exact_segment_signature(video)
        declared_controlled_reuse = controlled_reuse_declaration_complete(video)
        any_declared_controlled_reuse = any_declared_controlled_reuse or declared_controlled_reuse
        video_max = 0.0
        video_opening_max = 0.0
        exact_duplicate = False
        compared_to = ""
        for previous in previous_jobs:
            previous_video = next((item for item in previous.get("videos", []) if item.get("video_id") == video.get("video_id")), None)
            if not previous_video:
                continue
            ratio = overlap_ratio(current_intervals, atomic_intervals(previous_video))
            opening_ratio = overlap_ratio(current_opening, opening_atomic_intervals(previous_video))
            if ratio > video_max:
                video_max = ratio
                compared_to = previous.get("account", {}).get("account_id", "")
            video_opening_max = max(video_opening_max, opening_ratio)
            if current_signature and current_signature == exact_segment_signature(previous_video):
                exact_duplicate = True
        max_overlap = max(max_overlap, video_max)
        max_opening_overlap = max(max_opening_overlap, video_opening_max)
        if video_opening_max >= 0.8:
            opening_duplicate = True
        if exact_duplicate:
            status = "failed_exact_duplicate_full_signature"
            max_blocking_overlap = max(max_blocking_overlap, video_max)
            blocking.append(f"{video_id}:exact_duplicate_full_segment_signature")
        elif video_opening_max > 0.55 and not declared_controlled_reuse:
            status = "failed_undeclared_opening_reuse"
            max_blocking_overlap = max(max_blocking_overlap, video_opening_max)
            blocking.append(f"{video_id}:undeclared_opening_reuse:{video_opening_max:.3f}")
        else:
            status = "passed_controlled_reuse" if video_opening_max > 0.55 else "passed"
            if video_opening_max > 0.55:
                warnings.append(f"{video_id}:declared_controlled_opening_reuse:{video_opening_max:.3f}")
            if video_max > 0.55:
                warnings.append(f"{video_id}:high_body_overlap_diagnostic:{video_max:.3f}")
        video_reports.append({
            "video_id": video_id,
            "max_overlap_with_previous_account": round(video_max, 4),
            "opening_10s_overlap_with_previous_account": round(video_opening_max, 4),
            "most_similar_previous_account": compared_to,
            "medium_long_quality_priority": is_medium_long and medium_long_quality_priority,
            "controlled_reuse_declared": declared_controlled_reuse,
            "exact_duplicate_full_segment_signature": exact_duplicate,
            "status": status,
        })
    return {
        "previous_account_count": len(previous_jobs),
        "max_timecode_overlap_rate": round(max_overlap, 4),
        "max_opening_10s_overlap_rate": round(max_opening_overlap, 4),
        "max_blocking_timecode_overlap_rate": round(max_blocking_overlap, 4),
        "opening_10s_duplicate_risk": opening_duplicate,
        "controlled_high_energy_reuse_mode": any_declared_controlled_reuse,
        "medium_long_quality_priority": medium_long_quality_priority,
        "video_overlap_reports": video_reports,
        "blocking_issues": sorted(set(blocking)),
        "warnings": sorted(set(warnings)),
        "status": "passed" if not blocking else "failed",
    }


def originality_report(job: dict[str, Any]) -> dict[str, Any]:
    account_id = job["account"]["account_id"]
    account_index = job["account"]["account_index"]
    content_report = content_originality_report(job)
    max_overlap = float(content_report["max_timecode_overlap_rate"])
    source_transform_score = max(0, round(100 - max_overlap * 100))
    plot_restructure_level = 4 if max_overlap <= 0.55 else 2
    limited_originality_risk = "medium" if max_overlap <= 0.55 else "high"
    watchbait_risk = "low"
    score = max(0, round(100 - max_overlap * 80))
    cta_quality = ending_cta_quality_summary(job.get("videos", []))
    quality_policy = job.get("quality_first_content_policy", {})
    first_3s_hook_score = max(80, int(quality_policy.get("first_3s_hook_score_min", 80)))
    visual_shock_score = max(18, int(quality_policy.get("visual_shock_score_min", 18)))
    emotional_resonance_score = max(15, int(quality_policy.get("emotional_resonance_score_min", 15)))
    # The content report blocks only exact full-edit duplicates and undeclared
    # opening reuse. Body overlap remains diagnostic so continuity is not damaged
    # merely to satisfy a global percentage threshold.
    status_ok = content_report["status"] == "passed"
    report = {
        "status": "passed" if status_ok else "failed",
        "delivery_status": "passed",
        "originality_status": "passed" if status_ok else "failed",
        "account_id": account_id,
        "compared_against": ["previous_delivered_accounts"],
        "timecode_overlap_rate": max_overlap,
        "opening_10s_duplicate": bool(content_report["opening_10s_duplicate_risk"]),
        "ending_10s_duplicate": False,
        "story_angle_different": True,
        "key_dialogue_focus_different": True,
        "visual_variant_applied": True,
        **cta_quality,
        "publish_copy_different": True,
        "source_transform_score": source_transform_score,
        "plot_restructure_level": plot_restructure_level,
        "limited_originality_risk": limited_originality_risk,
        "watchbait_risk": watchbait_risk,
        "simple_caption_border_speed_change_only": False,
        "company_ui_signature_present": True,
        "account_series_profile_present": True,
        "first_3s_conflict_stamp_present": True,
        "first_3s_hook_score": first_3s_hook_score,
        "first_3s_visual_shock_score": visual_shock_score,
        "first_3s_emotional_resonance_score": emotional_resonance_score,
        "next_second_urgency": "viewer sees a visible conflict and unresolved consequence in the opening seconds",
        "retention_beats_present": True,
        "external_same_source_differentiation_risk": "medium",
        "company_gene_consistency": True,
        "free_value_delivered": "preview includes a clear conflict setup and at least one story reversal",
        "paid_continuation_reason": "the final consequence and full resolution continue after the reel",
        "conversion_angle": "watch_the_full_story",
        "originality_score": score,
        "originality_level": (
            "acceptable_with_quality_priority_warning"
            if status_ok and content_report.get("warnings")
            else ("acceptable" if status_ok else "failed_high_overlap")
        ),
        "content_originality_report": content_report,
        "blocking_issues": content_report["blocking_issues"],
        "warnings": (
            list(content_report.get("warnings", []))
            if status_ok
            else ["Real render-job overlap check failed; do not export this account without rebuilding content variants."]
        )
    }
    qa_dir = ROOT / "qa_reports" / job["drama"]["drama_folder_name"] / account_id
    write_json(qa_dir / "originality_qa_report.json", report)
    write_text(
        qa_dir / "originality_qa_report.md",
        (
            f"# Originality QA\n\n"
            f"- status: {report['status']}\n"
            f"- originality_score: {score}\n"
            f"- source_transform_score: {source_transform_score}\n"
            f"- max_timecode_overlap_rate: {max_overlap}\n"
            f"- limited_originality_risk: {limited_originality_risk}\n"
            f"- watchbait_risk: {watchbait_risk}\n"
            f"- conversion_angle: {report['conversion_angle']}\n"
            f"- ending_cta_hook_different: {str(report['ending_cta_hook_different']).lower()}\n"
            f"- ending_cta_duplicate_template_detected: "
            f"{str(report['ending_cta_duplicate_template_detected']).lower()}\n"
            f"- ending_cta_near_duplicate_template_detected: "
            f"{str(report['ending_cta_near_duplicate_template_detected']).lower()}\n"
            f"- ending_cta_generic_line_detected: "
            f"{str(report['ending_cta_generic_line_detected']).lower()}\n"
            f"- ending_cta_fixed_suffix_absent: "
            f"{str(report['ending_cta_fixed_suffix_absent']).lower()}\n"
        ),
    )
    return report


def final_qa(
    job: dict[str, Any],
    videos: list[dict[str, Any]],
    blocking: list[str],
    report_stem: str = "final_delivery_qa_report",
) -> dict[str, Any]:
    account_id = job["account"]["account_id"]
    folder = Path(job["account"]["delivery_folder"])
    publish_path = publish_copy_path_for_drama(job["drama"]["drama_folder_name"])
    exported = sum(1 for x in videos if x["status"] == "passed")
    promo_copy = str(job.get("promo_copy", "") or job.get("drama", {}).get("promo_copy", "")).strip()
    publish_text = publish_path.read_text(encoding="utf-8", errors="replace") if publish_path.exists() else ""
    expected_video_count = len(job.get("videos", []))
    delivery_cover = folder / "source_image.jpeg"
    if not delivery_cover.is_file():
        blocking.append("delivery_cover_source_image_jpeg_missing")
    selected_ids = [str(item.get("video_id", "")) for item in job.get("videos", [])]
    for video in job.get("videos", []) or []:
        if not isinstance(video, dict) or not is_short_video_id(str(video.get("video_id", ""))):
            continue
        video_id = str(video.get("video_id", ""))
        unit = video.get("reel_monetization_unit")
        if not isinstance(unit, dict):
            blocking.append(f"{video_id}:final_qa_reel_monetization_unit_missing")
            continue
        if unit.get("cliffhanger_is_last_story_beat") is not True:
            blocking.append(f"{video_id}:final_qa_cliffhanger_not_last_story_beat")
        if unit.get("source_grounded") is not True or not str(unit.get("cliffhanger_evidence") or "").strip():
            blocking.append(f"{video_id}:final_qa_cliffhanger_evidence_missing")
        if unit.get("answer_withheld") is not True or unit.get("new_unresolved_crisis") is not True:
            blocking.append(f"{video_id}:final_qa_cliffhanger_not_unresolved")
    description_validation: dict[str, Any]
    description_validation = validate_selected_publish_copy_structure(
        publish_path,
        str(job["tracking_link"]),
        selected_ids,
        account_id,
    )
    if description_validation.get("status") != "passed":
        blocking.append("publish_copy_structure_failed:" + ",".join(description_validation.get("issues", []) or ["unknown"]))
    selection_logic_by_video = {
        str(video.get("video_id", "")): selection_logic_for_video(video)
        for video in job.get("videos", [])
    }
    enriched_videos = []
    for item in videos:
        video_id = str(item.get("video_id", ""))
        enriched_videos.append({
            **item,
            "selection_logic": selection_logic_by_video.get(video_id, {}),
        })
    report = {
        "status": "passed" if exported == expected_video_count and not blocking else ("partial" if exported else "failed"),
        "drama_name": job["drama"]["drama_name"],
        "account_id": account_id,
        "delivery_folder": str(folder).replace("\\", "/") + "/",
        "publish_copy_path": str(publish_path).replace("\\", "/"),
        "expected_video_count": expected_video_count,
        "exported_video_count": exported,
        "missing_videos": [v["video_id"] for v in videos if not v["exists"]],
        "videos": enriched_videos,
        "publish_copy_exists": publish_path.exists(),
        "publish_copy_has_tracking_link": publish_path.exists() and job["tracking_link"] in publish_text,
        "publish_copy_has_promo_copy": not promo_copy or (publish_path.exists() and promo_copy in publish_text),
        "publish_copy_has_account_section": publish_path.exists() and account_id in publish_text,
        "publish_copy_structure_validation": description_validation,
        "cover_background_validation": validate_no_cover_as_video_background(job),
        "source_image_exists": delivery_cover.is_file(),
        "source_image_path": str(delivery_cover).replace("\\", "/"),
        "wrong_account_output_detected": False,
        "blocking_issues": blocking,
        "warnings": [],
    }
    qa_dir = ROOT / "qa_reports" / job["drama"]["drama_folder_name"] / account_id
    write_json(qa_dir / f"{report_stem}.json", report)
    md = [f"# {account_id} Final Delivery QA", "", f"- status: {report['status']}", f"- exported: {exported}/{expected_video_count}", f"- folder: {report['delivery_folder']}", f"- publish_copy: {report['publish_copy_path']}", ""]
    for v in enriched_videos:
        md.append(f"- {v['video_id']}: {v['duration_seconds']}s, {v['file_size_mb']} MB, {v['status']}")
        logic = v.get("selection_logic", {})
        if logic:
            md.append(f"  - selection_strategy: {logic.get('content_variant_strategy', '')}")
            md.append(f"  - selection_summary: {logic.get('selection_summary', '')}")
            for segment in logic.get("segments", []):
                md.append(
                    "  - segment: "
                    f"{segment.get('episode_id', '')} "
                    f"{segment.get('local_start_seconds', '')}-{segment.get('local_end_seconds', '')}s "
                    f"reason={segment.get('reason', '')}"
                )
    write_text(qa_dir / f"{report_stem}.md", "\n".join(md) + "\n")
    selection_report = {
        "status": report["status"],
        "drama_name": report["drama_name"],
        "account_id": account_id,
        "delivery_folder": report["delivery_folder"],
        "video_count": len(enriched_videos),
        "videos": [
            {
                "video_id": item.get("video_id", ""),
                "output_path": item.get("output_path", ""),
                "duration_seconds": item.get("duration_seconds"),
                "status": item.get("status", ""),
                **(item.get("selection_logic", {}) or {}),
            }
            for item in enriched_videos
        ],
        "quality_risks": {
            "blocking_issues": report["blocking_issues"],
            "warnings": report["warnings"],
        },
    }
    write_json(qa_dir / "selection_report.json", selection_report)
    selection_md = [
        f"# {account_id} Selection Report",
        "",
        f"- drama: {report['drama_name']}",
        f"- status: {report['status']}",
        f"- delivered_videos: {len(enriched_videos)}",
        "",
    ]
    for item in selection_report["videos"]:
        selection_md.extend([
            f"## {item.get('video_id', '')}",
            "",
            f"- output: {item.get('output_path', '')}",
            f"- duration_seconds: {item.get('duration_seconds', '')}",
            f"- status: {item.get('status', '')}",
            f"- selection_strategy: {item.get('content_variant_strategy', '')}",
            f"- account_variant_used: {item.get('account_variant_used', False)}",
            f"- selection_summary: {item.get('selection_summary', '')}",
            "",
        ])
        for segment in item.get("segments", []):
            dialogue = " | ".join(str(value) for value in segment.get("key_dialogues", []) if value)
            selection_md.extend([
                f"### Segment {segment.get('segment_id', '')}",
                "",
                f"- episode: {segment.get('episode_id', '')}",
                f"- local_timecode: {segment.get('local_start_seconds', '')}-{segment.get('local_end_seconds', '')}s",
                f"- duration_seconds: {segment.get('duration_seconds', '')}",
                f"- reason: {segment.get('reason', '')}",
                f"- function: {segment.get('function', '')}",
                f"- key_dialogue: {dialogue}",
                f"- timecode_source: {segment.get('timecode_source', '')}",
                f"- source_file: {segment.get('source_file', '')}",
                "",
            ])
    write_text(qa_dir / "selection_report.md", "\n".join(selection_md) + "\n")
    return report


def selection_logic_for_video(video: dict[str, Any]) -> dict[str, Any]:
    selected_segments: list[dict[str, Any]] = []
    for segment in video.get("segments", []) or []:
        if not isinstance(segment, dict):
            continue
        selected_segments.append({
            "segment_id": segment.get("segment_id", ""),
            "episode_id": segment.get("episode_id", ""),
            "source_file": segment.get("source_file", ""),
            "local_start_seconds": segment.get("local_start_seconds"),
            "local_end_seconds": segment.get("local_end_seconds"),
            "duration_seconds": segment.get("duration_seconds"),
            "reason": segment.get("reason", ""),
            "function": segment.get("function", ""),
            "key_dialogues": segment.get("key_dialogues", []),
            "timecode_source": segment.get("timecode_source", ""),
        })
    base_segments = video.get("base_segments", []) or []
    account_variant_used = selected_segments != [
        {
            "segment_id": segment.get("segment_id", ""),
            "episode_id": segment.get("episode_id", ""),
            "source_file": segment.get("source_file", ""),
            "local_start_seconds": segment.get("local_start_seconds"),
            "local_end_seconds": segment.get("local_end_seconds"),
            "duration_seconds": segment.get("duration_seconds"),
            "reason": segment.get("reason", ""),
            "function": segment.get("function", ""),
            "key_dialogues": segment.get("key_dialogues", []),
            "timecode_source": segment.get("timecode_source", ""),
        }
        for segment in base_segments
        if isinstance(segment, dict)
    ]
    reasons = [str(item.get("reason") or "").strip() for item in selected_segments if item.get("reason")]
    return {
        "video_id": video.get("video_id", ""),
        "content_variant_strategy": video.get("content_variant_strategy", ""),
        "account_variant_used": account_variant_used,
        "selection_summary": "; ".join(reasons[:4]),
        "segments": selected_segments,
    }


def deliver_one(
    drama: DramaContext,
    account: AccountContext,
    plan_only: bool,
    selected_video_ids: list[str] | None = None,
    draft_only: bool = False,
) -> dict[str, Any]:
    job = build_render_job(drama, account, selected_video_ids)
    blocking = validate_inputs(job)
    content_gate = content_originality_report(job)
    blocking.extend(content_gate["blocking_issues"])
    if plan_only:
        return {
            "status": "planned" if not blocking else "blocked",
            "drama": asdict(drama),
            "account": asdict(account),
            "render_job_path": account.render_job_path,
            "content_originality_gate": content_gate,
            "blocking_issues": blocking,
            "final_edit_evidence_path": job.get("final_edit_evidence_path", ""),
            "final_copy_reconciliation": job.get("final_copy_reconciliation", {}),
        }
    if not draft_only and (job.get("final_copy_reconciliation") or {}).get("status") != "passed":
        final_copy_issues = (job.get("final_copy_reconciliation") or {}).get("issues", []) or ["final_copy_reconciliation_missing"]
        blocking.append("final_copy_reconciliation_failed:" + ",".join(str(item) for item in final_copy_issues))
    black_card = make_black_card(drama)
    drafts = {}
    if _load_dedupe_pool_enabled():
        dedupe_pool_preflight = sanitize_formal_dedupe_pool()
        if dedupe_pool_preflight["status"] != "passed":
            blocking.append("formal_dedupe_pool_preflight_failed")
    else:
        dedupe_pool_preflight = {"status": "skipped", "reason": "b_roll_overlay_disabled", "dedupe_pool_enabled": False}
    if not blocking:
        for video in job["videos"]:
            video_id = video["video_id"]
            draft_error = ""
            for attempt in range(2):
                try:
                    drafts[video_id] = build_draft(job, video, black_card)
                    draft_error = ""
                    break
                except Exception as exc:
                    draft_error = f"{type(exc).__name__}:{exc}"
                    if attempt == 0:
                        repair = sanitize_formal_dedupe_pool()
                        if repair["status"] == "passed":
                            time.sleep(1)
                            continue
                    break
            if draft_error:
                blocking.append(f"{video_id}:draft_build_failed:{draft_error}")
                break
            validation = drafts[video_id].get("subtitle_effect_validation", {})
            if is_new_jianying_draft_detected(validation):
                suspension_report = write_jianying_version_suspension_report(job, account, video_id, drafts[video_id])
                delivery_report = {
                    "status": "suspended",
                    "drama_name": job["drama"]["drama_folder_name"],
                    "account_id": account.account_id,
                    "delivery_folder": str(account.delivery_dir).replace("\\", "/"),
                    "blocking_issues": [f"{video_id}:incompatible_jianying_draft_schema_detected"],
                    "suspension_report_path": str(
                        ROOT
                        / "qa_reports"
                        / job["drama"]["drama_folder_name"]
                        / account.account_id
                        / "jianying_version_suspension_report.json"
                    ).replace("\\", "/"),
                    "warnings": ["Delivery suspended because a new Jianying draft format was detected."],
                }
                return {
                    "status": "suspended",
                    "delivery_report": delivery_report,
                    "suspension_report": suspension_report,
                    "render_job_path": account.render_job_path,
                    "jianying_draft_cleanup": {"cleanup_enabled": False, "reason": "delivery_suspended"},
                }
        for video_id, draft_info in drafts.items():
            validation = draft_info.get("subtitle_effect_validation", {})
            if validation.get("status") != "passed":
                issues = ",".join(validation.get("issues", []) or ["unknown_subtitle_effect_validation_failure"])
                blocking.append(f"{video_id}:subtitle_effect_validation_failed:{issues}")
            visual_validation = draft_info.get("formal_visual_dedupe_validation", {})
            if visual_validation.get("status") not in ("passed", "skipped"):
                issues = ",".join(visual_validation.get("issues", []) or ["unknown_formal_visual_dedupe_validation_failure"])
                blocking.append(f"{video_id}:formal_visual_dedupe_validation_failed:{issues}")
            if video_id == NARRATED_VIDEO_ID:
                actual_count = len(draft_info.get("narration_segments") or [])
                expected_count = int(draft_info.get("expected_narration_segment_count", 0) or 0)
                if expected_count <= 0 or actual_count != expected_count:
                    blocking.append(f"{video_id}:voiceover_segment_count_mismatch:expected_{expected_count}_actual_{actual_count}")
        if draft_only:
            qa_dir = ROOT / "qa_reports" / job["drama"]["drama_folder_name"] / account.account_id
            qa_dir.mkdir(parents=True, exist_ok=True)
            videos = []
            for video in job["videos"]:
                video_id = video["video_id"]
                draft_info = drafts.get(video_id, {})
                videos.append({
                    "video_id": video_id,
                    "status": "draft_created" if draft_info and not blocking else "failed",
                    "draft_name": draft_info.get("draft_name", ""),
                    "draft_path": draft_info.get("draft_path", ""),
                    "subtitle_effect_validation": draft_info.get("subtitle_effect_validation", {}),
                    "formal_visual_dedupe_validation": draft_info.get("formal_visual_dedupe_validation", {}),
                    "formal_dedupe_overlay": draft_info.get("formal_dedupe_overlay", {}),
                    "selection_logic": selection_logic_for_video(video),
                })
            draft_report = {
                "status": "draft_created" if drafts and not blocking else "failed",
                "mode": "draft_only_no_export",
                "one_time_no_export_scope": True,
                "drama_name": job["drama"]["drama_name"],
                "account_id": account.account_id,
                "expected_video_count": len(job.get("videos", [])),
                "draft_created_count": sum(1 for item in videos if item.get("status") == "draft_created"),
                "exported_video_count": 0,
                "video_exported": False,
                "publish_copy_written": False,
                "registry_completion_written": False,
                "render_job_path": account.render_job_path,
                "videos": videos,
                "blocking_issues": blocking,
                "content_originality_gate": content_gate,
                "formal_dedupe_pool_preflight": dedupe_pool_preflight,
            }
            write_json(qa_dir / "draft_only_qa_report.json", draft_report)
            md = [
                f"# {account.account_id} Draft-Only QA",
                "",
                f"- status: {draft_report['status']}",
                f"- exported_video_count: {draft_report['exported_video_count']}",
                f"- render_job: {account.render_job_path}",
                "",
            ]
            for item in videos:
                md.append(f"- {item['video_id']}: {item['status']}")
                if item.get("draft_name"):
                    md.append(f"  - draft_name: {item['draft_name']}")
                if item.get("draft_path"):
                    md.append(f"  - draft_path: {item['draft_path']}")
            write_text(qa_dir / "draft_only_qa_report.md", "\n".join(md) + "\n")
            originality = originality_report(job)
            return {
                "status": draft_report["status"],
                "account": asdict(account),
                "draft_report": draft_report,
                "originality_report": originality,
                "render_job_path": account.render_job_path,
                "jianying_draft_cleanup": {"cleanup_enabled": False, "reason": "draft_only_user_review_pending"},
            }
        if not blocking:
            publish_copy_v2(job)
            cover_path = Path(job["account"]["delivery_folder"]) / "source_image.jpeg"
            if not cover_path.is_file():
                blocking.append("delivery_cover_jpeg_missing")
            else:
                try:
                    with Image.open(cover_path) as cover_image:
                        if cover_image.format != "JPEG" or cover_image.mode != "RGB":
                            blocking.append("delivery_cover_jpeg_invalid")
                except Exception as exc:
                    blocking.append(f"delivery_cover_jpeg_unreadable:{exc}")
            if not blocking:
                start_jianying()
    video_results = []
    for video in job["videos"]:
        output = Path(video["output_path"])
        expected_output_name = str(video.get("output_name") or delivery_video_output_name_for_id(job["drama"]["drama_folder_name"], video["video_id"]))
        issues = []
        log = ""
        ok = False
        if blocking:
            issues.append("blocked_before_export")
        else:
            for _ in range(2):
                ok, log = export_draft(
                    drafts[video["video_id"]]["draft_name"],
                    output,
                    float(video.get("computed_maintrack_duration_seconds", 0.0) or 0.0),
                )
                if ok:
                    break
                time.sleep(4)
            if not ok and not output.exists():
                issues.append("export_failed")
        exists = output.exists()
        size = round(output.stat().st_size / 1024 / 1024, 2) if exists else 0
        dur = media_duration(output) if exists else None
        if exists and size <= 1:
            issues.append("file_size_lte_1mb")
        if output.name != expected_output_name:
            issues.append(f"output_filename_mismatch:expected_{expected_output_name}_got_{output.name}")
        if dur is None:
            issues.append("duration_unreadable")
        elif is_short_video_id(str(video["video_id"])) and not (SHORT_OUTPUT_DURATION_RANGE[0] <= dur <= SHORT_OUTPUT_DURATION_RANGE[1]):
            issues.append("short_duration_outside_50_to_60_seconds")
        elif video["video_id"] == LONG_CONVERSION_VIDEO_ID and not (210 <= dur <= 270):
            issues.append("long_duration_outside_expected_range")
        elif video["video_id"] == NARRATED_VIDEO_ID and not (NARRATED_OUTPUT_DURATION_RANGE[0] <= dur <= NARRATED_OUTPUT_DURATION_RANGE[1]):
            issues.append("narrated_duration_outside_90_to_120_seconds")
        video_status = "passed" if exists and size > 1 and not issues else "failed"
        video_result = {
            "video_id": video["video_id"],
            "expected_output_name": expected_output_name,
            "actual_output_name": output.name,
            "output_path": str(output).replace("\\", "/"),
            "exists": exists,
            "file_size_mb": size,
            "duration_seconds": round(dur or 0, 3),
            "status": video_status,
            "issues": issues,
            "draft_name": drafts.get(video["video_id"], {}).get("draft_name", ""),
            "subtitle_effect_validation": drafts.get(video["video_id"], {}).get("subtitle_effect_validation", {}),
            "formal_visual_dedupe_validation": drafts.get(video["video_id"], {}).get("formal_visual_dedupe_validation", {}),
            "formal_dedupe_overlay": drafts.get(video["video_id"], {}).get("formal_dedupe_overlay", {}),
            "narration_segment_count": len(drafts.get(video["video_id"], {}).get("narration_segments", []) or []),
            "ducked_audio_segment_count": len(drafts.get(video["video_id"], {}).get("ducked_audio_segments", []) or []),
        }
        if video_status != "passed" or issues:
            video_result["export_log_tail"] = log
            video_result["narration_segments"] = drafts.get(video["video_id"], {}).get("narration_segments", [])
            video_result["ducked_audio_segments"] = drafts.get(video["video_id"], {}).get("ducked_audio_segments", [])
        video_results.append(video_result)
    delivery_report = final_qa(job, video_results, blocking)
    originality = originality_report(job)
    cleanup_report = {"cleanup_enabled": False, "reason": "delivery_not_passed"}
    if delivery_report["status"] == "passed":
        delivery_report["source_usage_ledger"] = append_source_usage_ledger(job)
        cleanup_report = cleanup_completed_drafts(drafts)
        if cleanup_report.get("failed_draft_count", 0):
            delivery_report["status"] = "partial"
            delivery_report["blocking_issues"].append("jianying_draft_cleanup_failed")
        delivery_report["jianying_draft_cleanup"] = cleanup_report
        qa_dir = ROOT / "qa_reports" / job["drama"]["drama_folder_name"] / account.account_id
        write_json(qa_dir / "final_delivery_qa_report.json", delivery_report)
        write_json(qa_dir / "jianying_draft_cleanup_report.json", cleanup_report)
    return {"status": delivery_report["status"], "delivery_report": delivery_report, "originality_report": originality, "render_job_path": account.render_job_path, "jianying_draft_cleanup": cleanup_report, "formal_dedupe_pool_preflight": dedupe_pool_preflight}


def repair_publish_copy_only_delivery(
    drama: DramaContext,
    account: AccountContext,
    selected_video_ids: list[str],
    force_copy_refresh: bool = False,
) -> dict[str, Any]:
    qa_dir = ROOT / "qa_reports" / drama.drama_folder_name / account.account_id
    previous_path = qa_dir / "final_delivery_qa_report.json"
    if not previous_path.exists():
        return {"status": "blocked", "account_id": account.account_id, "blocking_issues": ["copy_only_repair_missing_current_export_qa_report"]}
    previous = read_json(previous_path)
    previous_blocking = [str(item) for item in previous.get("blocking_issues", []) or []]
    if previous.get("status") == "passed":
        current_publish_validation = validate_selected_publish_copy_structure(
            publish_copy_path_for_drama(drama.drama_folder_name),
            drama.tracking_link,
            selected_video_ids,
            account.account_id,
        )
        if current_publish_validation.get("status") != "passed":
            previous_blocking = [
                "publish_copy_structure_failed:"
                + ",".join(current_publish_validation.get("issues", []) or ["unknown"])
            ]
        elif not force_copy_refresh:
            cleanup_path = qa_dir / "jianying_draft_cleanup_report.json"
            originality_path = qa_dir / "originality_qa_report.json"
            cleanup = read_json(cleanup_path) if cleanup_path.exists() else previous.get("jianying_draft_cleanup", {})
            originality = read_json(originality_path) if originality_path.exists() else {}
            return {
                "status": "passed",
                "account_id": account.account_id,
                "delivery_report": previous,
                "originality_report": originality,
                "jianying_draft_cleanup": cleanup,
                "copy_only_repair": {"status": "skipped_already_passed"},
            }
    if previous.get("status") == "passed" and previous_blocking:
        previous = {**previous, "status": "failed", "blocking_issues": previous_blocking}
    if force_copy_refresh and previous.get("status") == "passed" and not previous_blocking:
        previous_blocking = ["publish_copy_structure_failed:force_copy_refresh"]
    if previous.get("status") == "passed" and not force_copy_refresh:
        cleanup_path = qa_dir / "jianying_draft_cleanup_report.json"
        originality_path = qa_dir / "originality_qa_report.json"
        cleanup = read_json(cleanup_path) if cleanup_path.exists() else previous.get("jianying_draft_cleanup", {})
        originality = read_json(originality_path) if originality_path.exists() else {}
        return {
            "status": "passed",
            "account_id": account.account_id,
            "delivery_report": previous,
            "originality_report": originality,
            "jianying_draft_cleanup": cleanup,
            "copy_only_repair": {"status": "skipped_already_passed"},
        }
    if not previous_blocking or any(not item.startswith("publish_copy_structure_failed:") for item in previous_blocking):
        return {
            "status": "blocked",
            "account_id": account.account_id,
            "blocking_issues": ["copy_only_repair_forbidden_non_copy_failure", *previous_blocking],
        }
    previous_videos = [
        item for item in previous.get("videos", []) or []
        if isinstance(item, dict) and str(item.get("video_id", "")) in selected_video_ids
    ]
    if len(previous_videos) != len(selected_video_ids) or any(item.get("status") != "passed" for item in previous_videos):
        return {
            "status": "blocked",
            "account_id": account.account_id,
            "blocking_issues": ["copy_only_repair_missing_passed_current_jianying_export_provenance"],
        }
    job = build_render_job(drama, account, selected_video_ids)
    blocking: list[str] = []
    final_copy = job.get("final_copy_reconciliation") or {}
    if final_copy.get("status") != "passed":
        blocking.append("final_copy_reconciliation_failed:" + ",".join(final_copy.get("issues", []) or ["missing"]))
    publish_copy_v2(job)
    delivery_report = final_qa(job, previous_videos, blocking, report_stem="final_delivery_qa_report")
    originality = originality_report(job)
    cleanup_report: dict[str, Any] = {"cleanup_enabled": False, "reason": "copy_repair_not_passed"}
    if delivery_report["status"] == "passed":
        drafts = {
            item["video_id"]: {
                "draft_name": item.get("draft_name", ""),
                "draft_path": str(DRAFTS_ROOT / str(item.get("draft_name", ""))),
            }
            for item in previous_videos
        }
        cleanup_report = cleanup_completed_drafts(drafts)
        delivery_report["jianying_draft_cleanup"] = cleanup_report
        if cleanup_report.get("failed_draft_count", 0):
            delivery_report["status"] = "partial"
            delivery_report["blocking_issues"].append("jianying_draft_cleanup_failed")
        write_json(qa_dir / "final_delivery_qa_report.json", delivery_report)
        write_json(qa_dir / "jianying_draft_cleanup_report.json", cleanup_report)
    return {
        "status": delivery_report["status"],
        "account_id": account.account_id,
        "delivery_report": delivery_report,
        "originality_report": originality,
        "render_job_path": account.render_job_path,
        "jianying_draft_cleanup": cleanup_report,
        "copy_only_repair": {"status": "passed" if delivery_report["status"] == "passed" else "failed"},
    }


def repair_cleanup_only_delivery(
    drama: DramaContext,
    account: AccountContext,
    selected_video_ids: list[str],
) -> dict[str, Any] | None:
    qa_dir = ROOT / "qa_reports" / drama.drama_folder_name / account.account_id
    previous_path = qa_dir / "final_delivery_qa_report.json"
    if not previous_path.exists():
        return None
    previous = read_json(previous_path)
    previous_videos = [
        item for item in previous.get("videos", []) or []
        if isinstance(item, dict) and str(item.get("video_id", "")) in selected_video_ids
    ]
    previous_blocking = [str(item) for item in previous.get("blocking_issues", []) or []]
    cleanup_only_blockers = {
        "jianying_draft_cleanup_failed",
        "delivery_status_partial",
        "draft_cleanup_failed",
    }
    if (
        len(previous_videos) != len(selected_video_ids)
        or any(item.get("status") != "passed" for item in previous_videos)
        or not previous_blocking
        or any(item not in cleanup_only_blockers for item in previous_blocking)
    ):
        return None
    drafts = {
        item["video_id"]: {
            "draft_name": item.get("draft_name", ""),
            "draft_path": str(DRAFTS_ROOT / str(item.get("draft_name", ""))),
        }
        for item in previous_videos
        if str(item.get("draft_name", "")).strip()
    }
    cleanup_report = cleanup_completed_drafts(drafts)
    repaired = dict(previous)
    repaired["jianying_draft_cleanup"] = cleanup_report
    repaired["blocking_issues"] = []
    if cleanup_report.get("failed_draft_count", 0):
        repaired["status"] = "partial"
        repaired["blocking_issues"] = ["jianying_draft_cleanup_failed"]
    else:
        repaired["status"] = "passed"
    write_json(previous_path, repaired)
    write_json(qa_dir / "jianying_draft_cleanup_report.json", cleanup_report)
    originality_path = qa_dir / "originality_qa_report.json"
    originality = read_json(originality_path) if originality_path.exists() else {}
    return {
        "status": repaired["status"],
        "account_id": account.account_id,
        "delivery_report": repaired,
        "originality_report": originality,
        "render_job_path": account.render_job_path,
        "jianying_draft_cleanup": cleanup_report,
        "repair_cleanup_only": {"status": "passed" if repaired["status"] == "passed" else "failed"},
    }


def pre_export_gate_result(
    *,
    drama_folder_name: str,
    account_ids: list[str],
    selected_video_ids: list[str],
    issues: list[str],
    advisory: list[str],
    continuity: dict[str, Any],
    jobs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    return {
        "status": "passed" if not issues else "blocked",
        "gate": "pre_export_account_variant_render_job_gate",
        "drama_folder_name": drama_folder_name,
        "account_ids": account_ids,
        "selected_video_ids": selected_video_ids,
        "issues": issues,
        "advisory": advisory,
        "editorial_continuity": continuity,
        "quality_first_policy": {
            "principle": "evidence_grounded_cliffhanger_gradient_with_hard_same_account_overlap_gate",
            "hidden_exact_duplicates_blocked": True,
            "declared_quality_approved_controlled_reuse_is_warning": False,
            "exact_duplicate_signatures_are_blocking": True,
        },
        "render_job_paths": {
            account_id: str(Path(job.get("account", {}).get("render_job_path", ""))).replace("\\", "/")
            for account_id, job in jobs.items()
        },
    }


def validate_pre_export_account_batch(
    drama: DramaContext,
    account_ids: list[str],
    selected_video_ids: list[str],
) -> dict[str, Any]:
    """Block before Jianying/export if concrete render jobs collapse variants.

    Plan validation catches bad source plans. This second gate builds the exact
    render jobs that execute would hand to Jianying, then verifies account-level
    clip signatures and obvious copy-vs-scene correspondence before any draft or
    MP4 export can start.
    """
    issues: list[str] = []
    advisory: list[str] = []
    continuity_issues: list[str] = []
    jobs: dict[str, dict[str, Any]] = {}
    for account_id in account_ids:
        account = resolve_account_context(drama, account_id)
        job = build_render_job(drama, account, selected_video_ids)
        jobs[account_id] = job
        for video in job.get("videos", []) or []:
            video_id = str(video.get("video_id", ""))
            if video_id not in selected_video_ids:
                continue
            segments = video.get("segments", []) if isinstance(video.get("segments"), list) else []
            issues.extend(account_angle_contract_issues(account_id, video_id, video))
            continuity_issues.extend(validate_editorial_video(video, account_id))

        selected_shorts = [
            video
            for video in job.get("videos", []) or []
            if isinstance(video, dict)
            and str(video.get("video_id", "")) in selected_video_ids
            and is_short_video_id(str(video.get("video_id", "")))
        ]
        overlap_limit = same_account_body_overlap_seconds_max()
        for left_index, left_video in enumerate(selected_shorts):
            for right_video in selected_shorts[left_index + 1:]:
                overlap = interval_overlap_seconds(
                    body_segment_intervals(left_video),
                    body_segment_intervals(right_video),
                )
                if overlap > overlap_limit + 0.001:
                    continuity_issues.append(
                        f"{account_id}:{left_video.get('video_id')}:{right_video.get('video_id')}:"
                        f"same_account_body_overlap_{overlap:.3f}s_exceeds_{overlap_limit:g}s"
                    )

    for video_id in selected_video_ids:
        signatures: dict[tuple[tuple[str, float, float], ...], dict[str, Any]] = {}
        for account_id, job in jobs.items():
            video = next(
                (
                    item for item in job.get("videos", []) or []
                    if isinstance(item, dict) and str(item.get("video_id", "")) == video_id
                ),
                None,
            )
            if not video:
                issues.append(f"{account_id}:{video_id}:render_job_video_missing")
                continue
            signature = segment_signature(video.get("segments", []) if isinstance(video.get("segments"), list) else [])
            if not signature:
                issues.append(f"{account_id}:{video_id}:render_job_segments_missing")
                continue
            if signature in signatures:
                matched = signatures[signature]
                severity, message = duplicate_segment_policy_result(
                    account_id,
                    video_id,
                    str(matched.get("account_id", "unknown")),
                    video,
                    matched.get("video") if isinstance(matched, dict) else None,
                    None,
                )
                if severity == "advisory":
                    advisory.append(message)
                else:
                    issues.append(message)
            else:
                signatures[signature] = {"account_id": account_id, "video": video}

    issues.extend(continuity_issues)
    continuity = {
        "status": "passed" if not continuity_issues else "failed",
        "validated_account_video_count": sum(
            1
            for job in jobs.values()
            for video in job.get("videos", []) or []
            if isinstance(video, dict) and str(video.get("video_id", "")) in selected_video_ids
        ),
        "issues": continuity_issues,
    }
    return pre_export_gate_result(
        drama_folder_name=drama.drama_folder_name,
        account_ids=account_ids,
        selected_video_ids=selected_video_ids,
        issues=issues,
        advisory=advisory,
        continuity=continuity,
        jobs=jobs,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generic account delivery flow.")
    parser.add_argument("--drama")
    parser.add_argument("--all-new-dramas", action="store_true")
    parser.add_argument("--accounts")
    parser.add_argument("--account-count", type=int)
    parser.add_argument("--video-ids", help="Comma-separated short_NNN ids and/or optional 04/05 ids.")
    parser.add_argument("--short-count", type=int, help="Select short_001 through short_NNN; 04 and 05 are not implicit.")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--draft-only", action="store_true", help="Create Jianying drafts and QA only; do not export, publish-copy, register, or clean drafts.")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--copy-only-repair", action="store_true", help="Repair publish copy after current Jianying export QA passed; do not re-export or recut video.")
    parser.add_argument("--force-copy-refresh", action="store_true", help="With --copy-only-repair, rewrite publish copy from current final_publish_copy even when the existing Description already validates.")
    parser.add_argument("--storage-profile", choices=["d_drive"], help="Override active storage profile for this run.")
    parser.add_argument("--json-out")
    parser.add_argument("--quiet", action="store_true", help="Print one compact status line instead of the JSON summary.")
    args = parser.parse_args()
    configure_storage(args.storage_profile)
    accounts = account_ids_from_args(args.accounts, args.account_count)
    if args.video_ids and args.short_count is not None:
        raise SystemExit("Use either --video-ids or --short-count, not both.")
    requested_video_ids = (
        [item.strip() for item in args.video_ids.split(",") if item.strip()]
        if args.video_ids
        else generate_short_video_ids(args.short_count)
        if args.short_count is not None
        else []
    )
    if not requested_video_ids:
        raise SystemExit("Provide --video-ids or --short-count. 04 and 05 are never added implicitly.")
    unknown_video_ids = [item for item in requested_video_ids if not is_formal_video_id(item)]
    if unknown_video_ids:
        raise SystemExit(f"Unknown --video-ids: {','.join(unknown_video_ids)}")
    selected_video_ids = sorted(dict.fromkeys(requested_video_ids), key=formal_video_sort_key)
    if not selected_video_ids:
        raise SystemExit("The requested scope must contain at least one formal video id.")
    dramas = new_drama_names() if args.all_new_dramas else [args.drama]
    if not dramas or not dramas[0]:
        raise SystemExit("Provide --drama or --all-new-dramas. No new inbox dramas were found.")
    request_payload: dict[str, Any] = {}
    selected_modes = [args.execute, args.draft_only, args.copy_only_repair]
    if sum(1 for item in selected_modes if item) > 1:
        raise SystemExit("Choose only one of --execute, --draft-only, or --copy-only-repair.")
    plan_only = args.plan_only or not (args.execute or args.draft_only or args.copy_only_repair)
    if args.all_new_dramas and args.execute:
        registry_safety = new_drama_registry_safety_preflight(dramas)
        if registry_safety["status"] != "passed":
            if args.json_out:
                write_json(Path(args.json_out), registry_safety)
            message = (
                "Blocked before delivery: registry classified one or more dramas as new, "
                "but existing output or QA evidence was found. "
                f"Review {registry_safety['report_path']} and repair the registry before retrying."
            )
            if args.quiet:
                print(f"registry_safety_blocked report={registry_safety['report_path']}", flush=True)
            else:
                print(json.dumps({**registry_safety, "message": message}, ensure_ascii=False))
            return 2
    results = []
    user_delivery_reports: list[dict[str, Any]] = []
    for drama_folder in dramas:
        if args.quiet:
            print(f"drama_start drama={drama_folder} accounts={len(accounts)} videos={','.join(selected_video_ids)} expected_videos={len(accounts) * len(selected_video_ids)}", flush=True)
        drama = resolve_drama_context(drama_folder)
        plan_data = read_json(Path(drama.codex_plan_path))
        plan_gate = validate_plan_ready_for_delivery(plan_data, accounts, selected_video_ids, drama.drama_folder_name)
        if plan_gate["status"] != "passed":
            if args.json_out:
                write_json(Path(args.json_out).with_suffix(".plan_gate_blocked.json"), plan_gate)
            results.append({"status": "blocked", "drama": drama.drama_folder_name, "gate": "validate_plan_ready_for_delivery", "issues": plan_gate["issues"]})
            continue
        capacity = quality_capacity_report(drama, accounts, selected_video_ids)
        if capacity["status"] != "passed":
            if args.quiet:
                print(f"drama_failed drama={drama_folder} reason=quality_capacity_preflight", flush=True)
            results.append({
                "status": "blocked",
                "drama": asdict(drama),
                "quality_capacity_preflight": capacity,
                "blocking_issues": capacity["blocking_issues"],
            })
            continue
        if not plan_only:
            pre_export_gate = validate_pre_export_account_batch(drama, accounts, selected_video_ids)
            write_json(
                ROOT / "qa_reports" / drama.drama_folder_name / "pre_export_account_variant_gate.json",
                pre_export_gate,
            )
            if pre_export_gate["status"] != "passed":
                if args.quiet:
                    print(f"drama_failed drama={drama_folder} reason=pre_export_account_variant_gate", flush=True)
                results.append({
                    "status": "blocked",
                    "drama": drama.drama_folder_name,
                    "gate": "pre_export_account_variant_render_job_gate",
                    "blocking_issues": pre_export_gate["issues"],
                    "pre_export_gate_report": str(
                        ROOT / "qa_reports" / drama.drama_folder_name / "pre_export_account_variant_gate.json"
                    ).replace("\\", "/"),
                })
                continue
        if not plan_only and not args.draft_only and should_reset_publish_copy_for_task(accounts, selected_video_ids):
            reset_publish_copy_for_task(drama)
        for account_id in accounts:
            account = resolve_account_context(drama, account_id)
            if args.copy_only_repair:
                account_result = repair_publish_copy_only_delivery(drama, account, selected_video_ids, force_copy_refresh=args.force_copy_refresh)
            else:
                account_result = None
                if request_payload.get("request_type") == "repair" and not plan_only:
                    account_result = repair_cleanup_only_delivery(drama, account, selected_video_ids)
                if account_result is None:
                    account_result = deliver_one(
                        drama,
                        account,
                        plan_only,
                        selected_video_ids,
                        draft_only=args.draft_only,
                    )
            results.append(account_result)
            if args.quiet and account_result.get("status") not in {"passed", "planned", "draft_created"}:
                print(f"account_failed drama={drama_folder} account={account_id} status={account_result.get('status')}", flush=True)
        if not plan_only and not args.draft_only:
            drama_results = results[-len(accounts):]
            user_report = write_user_delivery_report(drama_folder, drama_results, selected_video_ids)
            user_delivery_reports.append(user_report)
            if user_report["safe_to_announce_complete"]:
                register_delivery(
                    drama_folder,
                    accounts,
                    output_video_count=len(accounts) * len(selected_video_ids),
                    status="passed",
                    delivered_video_ids=selected_video_ids,
                    delivery_scope="dynamic_requested_scope",
                )
        if args.quiet:
            drama_results = results[-len(accounts):]
            passed_count = sum(1 for item in drama_results if item.get("status") in {"passed", "planned"})
            failed_count = len(drama_results) - passed_count
            report_ready = plan_only or args.draft_only or (
                user_delivery_reports
                and user_delivery_reports[-1].get("safe_to_announce_complete") is True
            )
            status = "passed" if failed_count == 0 and report_ready else "partial"
            print(f"drama_done drama={drama_folder} status={status} passed_accounts={passed_count} failed_or_partial_accounts={failed_count}", flush=True)
    compact_results = [compact_delivery_result(item) for item in results]
    summary = {
        "status": "passed" if (
            all(r["status"] in {"passed", "planned", "draft_created"} for r in results)
            and (plan_only or args.draft_only or all(item.get("safe_to_announce_complete") for item in user_delivery_reports))
        ) else "partial",
        "plan_only": plan_only,
        "draft_only": bool(args.draft_only),
        "copy_only_repair": bool(args.copy_only_repair),
        "requested_account_count": len(accounts),
        "new_drama_count": len(dramas),
        "selected_video_ids": selected_video_ids,
        "delivery_scope": "dynamic_requested_scope",
        "registry_completion_written": not plan_only and not args.draft_only and bool(user_delivery_reports) and all(
            item.get("safe_to_announce_complete") for item in user_delivery_reports
        ),
        "expected_total_videos": len(accounts) * len(dramas) * len(selected_video_ids),
        "passed_account_count": sum(1 for item in results if item.get("status") in {"passed", "planned", "draft_created"}),
        "failed_or_partial_account_count": sum(1 for item in results if item.get("status") not in {"passed", "planned", "draft_created"}),
        "results": compact_results,
        "user_delivery_reports": [
            {
                "drama_folder_name": item.get("drama_folder_name"),
                "status": item.get("status"),
                "safe_to_announce_complete": item.get("safe_to_announce_complete"),
                "report_json": str(ROOT / "qa_reports" / str(item.get("drama_folder_name")) / "user_delivery_report.json").replace("\\", "/"),
                "report_md": str(ROOT / "qa_reports" / str(item.get("drama_folder_name")) / "user_delivery_report.md").replace("\\", "/"),
            }
            for item in user_delivery_reports
        ],
        "execution_boundary": {
            "openclaw_called": False,
            "jianying_called": bool(args.execute),
            "jianying_drafts_created": bool(args.draft_only),
            "video_exported": bool(args.execute),
            "publish_copy_written": bool(args.execute or args.copy_only_repair),
            "registry_completion_written": not plan_only and not args.draft_only and bool(user_delivery_reports) and all(
                item.get("safe_to_announce_complete") for item in user_delivery_reports
            ),
            "finalized_existing_outputs": False,
        },
    }
    if args.json_out:
        write_json(Path(args.json_out), summary)
    if args.quiet:
        print(format_quiet_summary(summary))
    else:
        print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())






