#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


_DEFAULT_VIDEO_IDS = [
    "01_part1_hook",
    "02_part2_relationship_emotion",
    "03_part3_truth_clue",
    "04_long_conversion_preview",
    "05_narrated_highlight",
]
URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", re.I)
EMOJI_PATTERN = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
DIRECTIONAL_CTA_EMOJI_PATTERN = re.compile(r"[🚨👇🔗👉✨🍿]")
RAW_MARKER_PATTERN = re.compile(
    r"(?i)\b(?:account_\d{2}\s+(?:reaction|pinned_comment|description)|"
    r"pinned_comment|facebook_description|description|hashtags)\s*:"
)
ACADEMIC_SUMMARY_PHRASES = (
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
GENERIC_REDIRECT_PHRASES = (
    "the twist everyone is waiting for",
    "changes everything",
    "the full story",
    "you won't believe",
    "watch now",
    "find out",
)

GOSSIP_STYLE_SIGNAL_PATTERN = re.compile(
    r"(?i)\b("
    r"toxic|trash|audacity|screaming|screamed|jaw|messy|betray(?:al|ed)?|"
    r"humiliat(?:e|ed|ion)|slap|karma|revenge|receipts?|exposed?|worthless|"
    r"froze|collapse[sd]?|blood|bleeding|mistress|destroy(?:ed|ing)?|"
    r"dismantl(?:e|ed|ing)|downfall|power move|pure cinema|legendary|"
    r"unreal|crushed|crumble[sd]?|fraud|fake|secret|CEO|empire"
    r")\b|[!?]"
)


def emoji_count(text: str) -> int:
    return len(EMOJI_PATTERN.findall(str(text or "")))


def gossip_style_signal_count(text: str) -> int:
    return len(GOSSIP_STYLE_SIGNAL_PATTERN.findall(str(text or "")))


def english_word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+(?:['鈥?][A-Za-z0-9]+)?", str(text or "")))
FIXED_PINNED_REDIRECT_PATTERN = re.compile(
    r"(?i)\blink\s+in\s+the\s+pinned\s+comment\s+below\s*[👇\.\!\?]*"
)
HASHTAG_MIN_COUNT = 3
HASHTAG_MAX_COUNT = 3
DESCRIPTION_BODY_MIN_WORDS = 40
DESCRIPTION_BODY_MAX_WORDS = 50
REQUIRED_BRAND_HASHTAG = "#MoboReels"

DANGLING_OUTLINE_ENDINGS = {"a", "an", "the", "and", "or", "but", "to", "of", "for", "from", "with", "by", "at", "in", "on", "into", "as", "then", "that", "which", "who", "whose", "her", "his", "their"}

# Authorized hashtags by drama genre (expanded 2026-07-11)
AUTHORIZED_HASHTAGS = frozenset({
    # Urban Revenge / Cheating / Annulment
    "#ToxicHusband", "#MistressExposed", "#BetrayalDrama", "#FaceSlap",
    "#SecretHeiress", "#DukesDaughter", "#TheRebornHeiress", "#FromOrphanToHeiress",
    "#AnnulmentDrama", "#SecretBillionaire", "#HiddenIdentity",
    # Werewolf / Fantasy / Fated Mates
    "#WerewolfRomance", "#FatedMates", "#AlphaMale", "#WolfShifter", "#WerewolfDrama",
    "#PossessiveAlpha", "#RarePower",
    # Billionaire / CEO / Arranged Marriage
    "#ArrangedMarriage", "#DisfiguredCEO", "#MarriageFirstLoveLater",
    # Universal Core Tropes
    "#RevengeStory", "#PowerReversal", "#InstantKarma",
    "#PublicHumiliation", "#MaleRegret", "#HappyEnding",
    # Universal Industry (MUST appear at end of every video)
    "#ShortDrama", "#DramaReels", "#ReelsDrama", "#MiniSeries", "#BingeWatch", "#PlotTwist", "#MoboReels",
})

GENERIC_TEMPLATE_PATTERNS = (
    r"^this\s+.+?\s+cut\s+opens\s+on\b",
    r"^this\s+cut\s+throws\s+the\s+first\s+toxic\s+receipt\s+fast\b",
    r"^nobody\s+in\s+this\s+toxic\s+scene\s+gets\s+to\s+look\s+innocent\b",
    r"^the\s+opening\s+humiliation\s+makes\s+the\s+whole\s+cut\s+feel\s+personal\b",
    r"^this\s+account'?s\s+cut\s+puts\s+toxic\s+audacity\s+on\s+screen\b",
    r"^the\s+drama\s+opens\s+like\s+a\s+toxic\s+receipt\b",
    r"\bthen\s+.+?\s+pushes\s+the\s+same\s+fight\s+toward\b",
    r"^drop\s+your\s+verdict\s+in\s+the\s+pinned\s+comment\b",
    r"^that\s+last\s+beat\s+is\s+nasty\b",
    r"\bi\s+am\s+stuck\s+on\s+this\s+part\b",
    r"\bmy\s+vote\s+changed\s+the\s+second\b",
    r"\bthis\s+is\s+the\s+scene\s+i\s+would\s+argue\s+about\b",
    r"\bthat\s+ending\s+is\s+not\s+small\b",
    r"\bthe\s+earlier\s+evidence\s+already\s+made\s+this\s+conflict\s+impossible\s+to\s+ignore\b",
)
OVERSTATED_EPISODE_RANGE_PATTERN = re.compile(
    r"(?i)\b(?:episodes?\s*)?\d+\s*-\s*(?:\d{2,3}|100)\b"
)

BROKEN_DIALOGUE_FINGERPRINT_PATTERNS = (
    r"(?i)\bi\s+didn'?t\s+know\b",
    r"(?i)\bmake\s+(?:her|him|them)\s+do\s+it\b",
    r"(?i)\blast\s+week,\s*down\s+the\s+stairs\b",
    r"(?i)\b(?:last\s+week|yesterday|tomorrow),\s*(?:down|up|over|there|here)\b",
    r"(?i):\s*(?:[A-Za-z']+\s+){0,3}(?:a|an|and|are|as|at|be|but|by|for|from|had|has|have|he|her|him|his|i|if|in|into|is|it|me|my|of|on|or|she|that|the|their|then|they|this|to|was|we|were|what|when|while|who|with|you|your)[.!?]?$",
)

PINNED_OPENING_TEMPLATE_PATTERNS = (
    r"(?i)\bthat\s+last\s+beat\s+is\s+nasty\b",
    r"(?i)\bi\s+am\s+stuck\s+on\s+this\s+part\b",
    r"(?i)\bmy\s+vote\s+changed\s+the\s+second\b",
    r"(?i)\bthis\s+is\s+the\s+scene\s+i\s+would\s+argue\s+about\b",
    r"(?i)\bthat\s+ending\s+is\s+not\s+small\b",
)

MALE_OR_BL_PERSONA_PATTERN = re.compile(
    r"(?i)\b(bl|boys'? love|boy\s+love|male\s+luna|first\s+male\s+luna|"
    r"male\s+lead|male\s+protagonist|gay\s+romance|omega|alpha\s+king)\b"
)
FEMALE_LEAD_PERSONA_PATTERN = re.compile(r"(?i)\b(heroine|female\s+lead|female\s+protagonist|big\s+female\s+lead)\b")
FEMALE_PRONOUN_PERSONA_PATTERN = re.compile(r"(?i)\b(heroine|she|her|hers)\b")


def infer_publish_persona(drama_title: str = "", outline: str = "") -> str:
    source = " ".join([str(drama_title or ""), str(outline or "")])
    if MALE_OR_BL_PERSONA_PATTERN.search(source):
        return "male_or_bl_lead"
    if FEMALE_LEAD_PERSONA_PATTERN.search(source):
        return "female_lead"
    return "unknown"


def persona_adaptation_issues(video_id: str, viewer_text: str, drama_title: str = "", outline: str = "") -> list[str]:
    persona = infer_publish_persona(drama_title, outline)
    if persona != "male_or_bl_lead":
        return []
    forbidden = sorted({match.group(1).lower() for match in FEMALE_PRONOUN_PERSONA_PATTERN.finditer(viewer_text)})
    if not forbidden:
        return []
    return [f"{video_id}:persona_gender_mismatch_for_male_or_bl_lead:{','.join(forbidden)}"]


def pinned_first_sentence(text: str) -> str:
    first_line = next((line.strip() for line in str(text or "").splitlines() if line.strip()), "")
    if not first_line:
        return ""
    return re.split(r"(?<=[.!?])\s+", first_line, maxsplit=1)[0].strip()


def expected_drama_hashtag(drama_title: str = "") -> str:
    words = re.findall(r"[A-Za-z0-9]+", str(drama_title or ""))
    return "#" + "".join(word[:1].upper() + word[1:] for word in words) if words else ""


def hashtag_protocol_issues(video_id: str, tags: list[str], drama_title: str = "") -> list[str]:
    issues: list[str] = []
    if len(tags) != 3 or not all(tag.startswith("#") for tag in tags):
        issues.append(f"{video_id}:hashtags_must_be_exact_category_title_moboreels")
        return issues
    if tags[0] not in AUTHORIZED_HASHTAGS or tags[0] == REQUIRED_BRAND_HASHTAG:
        issues.append(f"{video_id}:category_hashtag_failed")
    expected = expected_drama_hashtag(drama_title)
    if expected and tags[1] != expected:
        issues.append(f"{video_id}:drama_title_hashtag_failed:expected_{expected}_got_{tags[1]}")
    if not expected and not re.fullmatch(r"#[A-Z][A-Za-z0-9]{2,}", tags[1]):
        issues.append(f"{video_id}:drama_title_hashtag_shape_failed")
    if tags[2] != REQUIRED_BRAND_HASHTAG:
        issues.append(f"{video_id}:brand_hashtag_must_be_moboreels")
    if any(tag in {"#ShortDrama", "#DramaReels", "#MiniSeries"} for tag in tags[1:]):
        issues.append(f"{video_id}:old_industry_tail_hashtags_forbidden")
    return issues


def pinned_comment_protocol_issues(video_id: str, pinned: str, tracking_link: str = "") -> list[str]:
    issues: list[str] = []
    lines = [line.strip() for line in str(pinned or "").splitlines() if line.strip()]
    if len(lines) != 3:
        issues.append(f"{video_id}:pinned_comment_must_be_exact_3_part_conversion_loop")
        return issues
    if not lines[0].startswith("😭🔥"):
        issues.append(f"{video_id}:pinned_comment_part1_must_start_pain_emoji")
    if "?" in lines[0]:
        issues.append(f"{video_id}:pinned_comment_part1_must_be_pain_recap_not_question")
    if not lines[1].startswith("💅👑"):
        issues.append(f"{video_id}:pinned_comment_part2_must_start_contrast_emoji")
    if "?" not in lines[1]:
        issues.append(f"{video_id}:pinned_comment_part2_must_be_final_second_fomo_question")
    if not lines[2].startswith("🚨👇✨"):
        issues.append(f"{video_id}:pinned_comment_part3_must_start_cta_arrow_emoji")
    if tracking_link and tracking_link not in lines[2]:
        issues.append(f"{video_id}:pinned_comment_part3_missing_tracking_link")
    if OVERSTATED_EPISODE_RANGE_PATTERN.search(lines[2]):
        issues.append(f"{video_id}:pinned_comment_overstated_episode_range_forbidden")
    return issues


def account_number_from_id(account_id: str = "") -> int:
    match = re.search(r"(\d+)$", str(account_id or ""))
    return int(match.group(1)) if match else 0


def description_dimension_issues(video_id: str, first_sentence: str, account_id: str = "") -> list[str]:
    account_number = account_number_from_id(account_id)
    if account_number in {1, 2} and not re.search(r"(?i)\btoxic\s+audacity\b|\btrapped\b|\bsuffers?\b|\bbetrayal\b", first_sentence):
        return [f"{video_id}:description_first_sentence_wrong_account_dimension_protagonist_crisis"]
    if account_number in {3, 4} and not re.search(r"(?i)\bturns?\b.*\b(counterattack|revenge|power|cracking)\b|\bripped\b|\bclaim\b", first_sentence):
        return [f"{video_id}:description_first_sentence_wrong_account_dimension_counterattack"]
    if account_number in {5, 6} and not re.search(r"(?i)\bwhen\b.*\bsteps?\b.*\bprotect\b|\bprotect(?:s|ed|ing)?\b.*\bover\b", first_sentence):
        return [f"{video_id}:description_first_sentence_wrong_account_dimension_powerful_protector"]
    if account_number in {7, 8} and "?" not in first_sentence:
        return [f"{video_id}:description_first_sentence_wrong_account_dimension_suspense_question"]
    return []


def broken_dialogue_fingerprint_issues(video_id: str, viewer_text: str) -> list[str]:
    issues = []
    for pattern in BROKEN_DIALOGUE_FINGERPRINT_PATTERNS:
        if re.search(pattern, viewer_text):
            issues.append(f"{video_id}:broken_dialogue_fingerprint_forbidden")
            break
    return issues


def complete_viral_outline(text: str) -> bool:
    words = re.findall(r"[A-Za-z0-9]+(?:['鈥?][A-Za-z0-9]+)?", text or "")
    return 8 <= len(words) <= 50 and bool(re.search(r"[.!?]\s*$", text or "")) and words[-1].lower() not in DANGLING_OUTLINE_ENDINGS


def split_video_blocks(text: str, video_ids: list[str]) -> list[tuple[str, list[str]]]:
    text = text.lstrip("\ufeff")
    text = re.sub(r"(?m)^account_\d{2}\s*$", "", text)
    positions = []
    for video_id in video_ids:
        for match in re.finditer(rf"(?m)^{re.escape(video_id)}:?\s*$", text):
            positions.append((match.start(), video_id))
    positions.sort()
    blocks: list[tuple[str, list[str]]] = []
    for index, (start, video_id) in enumerate(positions):
        end = positions[index + 1][0] if index + 1 < len(positions) else len(text)
        raw = text[start:end].strip("\n")
        blocks.append((video_id, raw.splitlines()))
    return blocks


def split_account_sections(text: str) -> dict[str, str]:
    matches = list(re.finditer(r"(?m)^(account_\d{2})\s*$", text))
    sections = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1)] = text[match.end():end].strip()
    return sections


def _first_nonempty_after(block: list[str], heading: str) -> str:
    try:
        start = block.index(heading) + 1
    except ValueError:
        return ""
    for line in block[start:]:
        value = line.strip()
        if value:
            return value
    return ""


def _heading(block: list[str], *candidates: str) -> str:
    for candidate in candidates:
        if candidate in block:
            return candidate
    return ""


def _section_lines(block: list[str], heading: str, next_headings: tuple[str, ...]) -> list[str]:
    try:
        start = block.index(heading) + 1
    except ValueError:
        return []
    end = len(block)
    for idx in range(start, len(block)):
        if block[idx].strip() in next_headings:
            end = idx
            break
    return [line.strip() for line in block[start:end] if line.strip()]


def validate_new_block(
    video_id: str,
    block: list[str],
    tracking_link: str,
    drama_title: str = "",
    outline: str = "",
    account_id: str = "",
) -> tuple[list[str], str]:
    issues: list[str] = []
    if not block or block[0].strip().rstrip(":") != video_id:
        issues.append(f"{video_id}:line1_video_id_failed")
    desc_heading = _heading(block, "## Video Description", "Video Description:")
    pinned_heading = _heading(block, "## Pinned Comment", "Pinned Comment:")
    if not desc_heading:
        issues.append(f"{video_id}:missing_video_description")
    if not pinned_heading:
        issues.append(f"{video_id}:missing_pinned_comment")
    description_lines = _section_lines(block, desc_heading, (pinned_heading,)) if desc_heading and pinned_heading else []
    required_watch_line = f"✅Watch👉{tracking_link}" if tracking_link else "✅Watch👉"
    if not description_lines:
        issues.append(f"{video_id}:video_description_section_empty")
        body_lines: list[str] = []
    else:
        first_line = description_lines[0].strip()
        if first_line != required_watch_line:
            issues.append(f"{video_id}:missing_or_invalid_watch_link_line")
        body_lines = description_lines[1:]
    desc_lines = [line.strip() for line in body_lines if line.strip() and not line.strip().startswith("#")]
    desc = " ".join(desc_lines).strip()
    if not re.search(r"[A-Za-z]", desc):
        issues.append(f"{video_id}:video_description_missing_english_copy")
    description_section = "\n".join(body_lines)
    if URL_PATTERN.search(description_section) or (tracking_link and tracking_link in description_section):
        issues.append(f"{video_id}:video_description_contains_url")
    if "pinned comment" not in desc.lower():
        issues.append(f"{video_id}:video_description_missing_pinned_comment_redirect")
    if FIXED_PINNED_REDIRECT_PATTERN.search(desc):
        issues.append(f"{video_id}:fixed_pinned_comment_redirect_template_forbidden")
    desc_word_count = english_word_count(desc)
    if desc and not (DESCRIPTION_BODY_MIN_WORDS <= desc_word_count <= DESCRIPTION_BODY_MAX_WORDS):
        issues.append(f"{video_id}:video_description_not_40_50_words:{desc_word_count}")
    first_30_words = " ".join(re.findall(r"[A-Za-z0-9]+(?:['鈥?][A-Za-z0-9]+)?", desc)[:30])
    if desc and not re.search(r"(?i)\b(toxic|betrayal|betraying|gaslighting|humiliation|revenge|protect|power|secret|twist|karma|receipts?)\b", first_30_words):
        issues.append(f"{video_id}:video_description_first_30_words_missing_core_conflict")
    description_sentences = [part for part in re.split(r"(?<=[.!?])\s+", desc) if part.strip()]
    if len(description_sentences) != 3:
        issues.append(f"{video_id}:video_description_not_3_sentences")
    if description_sentences:
        issues.extend(description_dimension_issues(video_id, description_sentences[0], account_id))
        last_sentence = description_sentences[-1].lower()
        for phrase in GENERIC_REDIRECT_PHRASES:
            if phrase in last_sentence:
                issues.append(f"{video_id}:generic_pinned_comment_redirect_forbidden:{phrase.replace(' ', '_')}")
    if desc and gossip_style_signal_count(desc) < 2:
        issues.append(f"{video_id}:publish_copy_gossip_style_too_weak")
    tag_lines = [line.strip() for line in (description_section.splitlines() if description_section else []) if line.strip().startswith("#")]
    tags = tag_lines[-1].split() if tag_lines else []
    issues.extend(hashtag_protocol_issues(video_id, tags, drama_title))
    pinned = "\n".join(_section_lines(block, pinned_heading, ("## Comment Interaction", "Comment Interaction:")) if pinned_heading else [])
    if tracking_link and tracking_link not in pinned:
        issues.append(f"{video_id}:pinned_comment_missing_tracking_link")
    if pinned and emoji_count(pinned) < 4:
        issues.append(f"{video_id}:pinned_comment_missing_visual_emoji_layout")
    if pinned and not DIRECTIONAL_CTA_EMOJI_PATTERN.search(pinned):
        issues.append(f"{video_id}:pinned_comment_missing_directional_cta_emoji")
    pinned_opening = pinned_first_sentence(pinned)
    if pinned and not pinned_opening:
        issues.append(f"{video_id}:pinned_comment_first_sentence_missing")
    if pinned_opening:
        for pattern in PINNED_OPENING_TEMPLATE_PATTERNS:
            if re.search(pattern, pinned_opening):
                issues.append(f"{video_id}:pinned_comment_mechanical_opening_forbidden")
                break
    issues.extend(pinned_comment_protocol_issues(video_id, pinned, tracking_link))
    viewer_text = "\n".join([desc, pinned])
    issues.extend(persona_adaptation_issues(video_id, viewer_text, drama_title, outline))
    issues.extend(broken_dialogue_fingerprint_issues(video_id, viewer_text))
    if generic_template_signal_count(viewer_text) >= 2:
        issues.append(f"{video_id}:publish_copy_template_too_repetitive")
    if RAW_MARKER_PATTERN.search(viewer_text):
        issues.append(f"{video_id}:raw_internal_marker_in_viewer_text")
    lowered_viewer_text = viewer_text.lower()
    for phrase in ACADEMIC_SUMMARY_PHRASES:
        if phrase in lowered_viewer_text:
            issues.append(f"{video_id}:academic_summary_phrase_forbidden:{phrase.replace(' ', '_')}")
    return issues, desc


def hashtag_signature_from_block(block: list[str]) -> str:
    if "## Video Description" in block:
        desc_heading = _heading(block, "## Video Description", "Video Description:")
        pinned_heading = _heading(block, "## Pinned Comment", "Pinned Comment:")
        description_lines = _section_lines(block, desc_heading, (pinned_heading,)) if desc_heading and pinned_heading else []
        body_lines = description_lines[1:] if description_lines else []
        tag_lines = [line.strip() for line in ("\n".join(body_lines).splitlines() if body_lines else []) if line.strip().startswith("#")]
        return " ".join(tag_lines[-1].split()) if tag_lines else ""
    return " ".join(block[3].split()) if len(block) > 3 else ""


def pinned_redirect_signature(desc: str) -> str:
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(desc or "")) if part.strip()]
    pinned_sentences = [sentence for sentence in sentences if "pinned comment" in sentence.lower()]
    if not pinned_sentences:
        return ""
    signature = re.sub(r"[^a-z0-9\s]", "", pinned_sentences[-1].lower())
    signature = re.sub(r"\s+", " ", signature).strip()
    return signature


def generic_template_signal_count(text: str) -> int:
    lowered = re.sub(r"\s+", " ", str(text or "").lower()).strip()
    return sum(1 for pattern in GENERIC_TEMPLATE_PATTERNS if re.search(pattern, lowered))


def validate_selected_scope(path: Path, tracking_link: str, expected_video_ids: list[str], account_id: str, video_ids: list[str] | None = None) -> dict:
    if video_ids is None:
        video_ids = expected_video_ids
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    sections = split_account_sections(text)
    issues = []
    section = sections.get(account_id, "")
    blocks = split_video_blocks(section, video_ids)
    found_ids = [video_id for video_id, _ in blocks]
    missing_ids = [video_id for video_id in expected_video_ids if video_id not in found_ids]
    if missing_ids:
        issues.append(f"{account_id}:missing_selected_video_ids_{','.join(missing_ids)}")
    current_copies = {}
    for video_id, block in blocks:
        if video_id not in expected_video_ids:
            continue
        if "## Video Description" in block:
            block_issues, copy = validate_new_block(video_id, block, tracking_link, account_id=account_id)
            issues.extend(f"{account_id}:{item}" for item in block_issues)
            current_copies[video_id] = copy
            continue
        if len(block) < 8:
            issues.append(f"{account_id}:{video_id}:expected_at_least_8_lines")
            continue
        if block[1].strip() != f"鉁匴atch馃憠:{tracking_link}":
            issues.append(f"{account_id}:{video_id}:watch_cta_failed")
        copy = block[2].strip()
        if not re.search(r"[A-Za-z]", copy):
            issues.append(f"{account_id}:{video_id}:video_copy_failed")
        current_copies[video_id] = copy
    for other_account, other_section in sections.items():
        if other_account == account_id:
            continue
        other_copies = {}
        for other_video_id, other_block in split_video_blocks(other_section, video_ids):
            if "## Video Description" in other_block:
                _, other_copy = validate_new_block(other_video_id, other_block, tracking_link, account_id=other_account)
                other_copies[other_video_id] = other_copy
            elif len(other_block) >= 3:
                other_copies[other_video_id] = other_block[2].strip()
        for video_id, copy in current_copies.items():
            if copy and other_copies.get(video_id) == copy:
                issues.append(f"{account_id}:{video_id}:duplicates_{other_account}_video_copy")
    redirect_signatures = {
        video_id: pinned_redirect_signature(copy)
        for video_id, copy in current_copies.items()
        if pinned_redirect_signature(copy)
    }
    for other_account, other_section in sections.items():
        if other_account == account_id:
            continue
        for other_video_id, other_block in split_video_blocks(other_section, video_ids):
            other_copy = ""
            if "## Video Description" in other_block:
                _, other_copy = validate_new_block(other_video_id, other_block, tracking_link, account_id=other_account)
            elif len(other_block) >= 3:
                other_copy = other_block[2].strip()
            other_sig = pinned_redirect_signature(other_copy)
            if other_sig and redirect_signatures.get(other_video_id) == other_sig:
                issues.append(f"{account_id}:{other_video_id}:duplicate_pinned_comment_redirect_matches_{other_account}")
    return {
        "status": "passed" if not issues else "failed",
        "publish_copy_structure_ok": not issues,
        "path": str(path).replace("\\", "/"),
        "tracking_link": tracking_link,
        "account_id": account_id,
        "expected_video_ids": expected_video_ids,
        "issues": issues,
    }


def validate(path: Path, tracking_link: str, video_ids: list[str] | None = None) -> dict:
    if video_ids is None:
        video_ids = list(_DEFAULT_VIDEO_IDS)
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    blocks = split_video_blocks(text, video_ids)
    issues = []
    header_lines = [line.strip() for line in text.lstrip("\ufeff").splitlines() if line.strip()][:2]
    if len(header_lines) < 2:
        issues.append("missing_drama_title_and_outline_header")
        drama_title = ""
        outline = ""
    else:
        drama_title, outline = header_lines
        if not complete_viral_outline(outline):
            issues.append("header_outline_must_be_complete_viral_english_sentence_no_more_than_50_words")
    expected_block_count = len(video_ids)
    if len(blocks) < expected_block_count or len(blocks) % expected_block_count != 0:
        issues.append(f"expected_{expected_block_count}_blocks_per_account")
    video_copies = []
    video_copies_by_id: dict[str, list[str]] = {}
    redirect_signatures_by_id: dict[str, list[str]] = {}
    hashtag_signatures_by_id: dict[str, list[str]] = {}
    for index, (video_id, block) in enumerate(blocks):
        expected_video_id = video_ids[index % len(video_ids)]
        if video_id != expected_video_id:
            issues.append(f"block_{index + 1}:expected_{expected_video_id}_got_{video_id}")
        if not block:
            issues.append(f"missing_block:{video_id}")
            continue
        if "## Video Description" in block:
            account_id = f"account_{index // len(video_ids) + 1:02d}"
            block_issues, copy = validate_new_block(video_id, block, tracking_link, drama_title, outline, account_id=account_id)
            issues.extend(block_issues)
            tag_sig = hashtag_signature_from_block(block)
            if tag_sig:
                hashtag_signatures_by_id.setdefault(video_id, []).append(tag_sig)
            if copy:
                video_copies.append(copy)
                video_copies_by_id.setdefault(video_id, []).append(copy)
                redirect_signature = pinned_redirect_signature(copy)
                if redirect_signature:
                    redirect_signatures_by_id.setdefault(video_id, []).append(redirect_signature)
            continue
        if len(block) < 8:
            issues.append(f"{video_id}:expected_at_least_8_lines")
            continue
        if block[0].strip() != f"{video_id}:":
            issues.append(f"{video_id}:line1_video_id_failed")
        if block[1].strip() != f"鉁匴atch馃憠:{tracking_link}":
            issues.append(f"{video_id}:line2_watch_cta_failed")
        if not re.search(r"[A-Za-z]", block[2]):
            issues.append(f"{video_id}:line3_video_copy_failed")
        else:
            copy = block[2].strip()
            video_copies.append(copy)
            video_copies_by_id.setdefault(video_id, []).append(copy)
            redirect_signature = pinned_redirect_signature(copy)
            if redirect_signature:
                redirect_signatures_by_id.setdefault(video_id, []).append(redirect_signature)
        tags = block[3].split()
        if tags:
            hashtag_signatures_by_id.setdefault(video_id, []).append(" ".join(tags))
        issues.extend(hashtag_protocol_issues(video_id, tags, drama_title))
        if block[4].strip() != drama_title:
            issues.append(f"{video_id}:line5_drama_title_failed")
        if block[5].strip() != outline or not complete_viral_outline(block[5].strip()):
            issues.append(f"{video_id}:line6_outline_failed")
        if block[6].strip() != "Continue the full story here:":
            issues.append(f"{video_id}:line7_continue_failed")
        if block[7].strip() != tracking_link:
            issues.append(f"{video_id}:line8_tracking_link_failed")
    if len(video_copies) >= 5 and len(set(video_copies)) == 1:
        issues.append("video_specific_copy_repeated_for_all_videos")
    for video_id, copies in video_copies_by_id.items():
        if len(copies) > 1 and len(copies) != len(set(copies)):
            issues.append(f"{video_id}:duplicate_copy_across_accounts")
    for video_id, signatures in redirect_signatures_by_id.items():
        if len(signatures) > 1 and len(signatures) != len(set(signatures)):
            issues.append(f"{video_id}:duplicate_pinned_comment_redirect_across_accounts")
    return {
        "status": "passed" if not issues else "failed",
        "publish_copy_structure_ok": not issues,
        "path": str(path).replace("\\", "/"),
        "tracking_link": tracking_link,
        "account_section_count": len(blocks) // 5 if len(blocks) >= 5 and len(blocks) % 5 == 0 else 0,
        "video_block_count": len(blocks),
        "issues": issues,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", "--publish-copy", dest="path", required=True)
    parser.add_argument("--tracking-link", required=True)
    parser.add_argument("--video-ids")
    parser.add_argument("--json-out")
    args = parser.parse_args()
    video_ids = [v.strip() for v in args.video_ids.split(",")] if args.video_ids else list(_DEFAULT_VIDEO_IDS)
    result = validate(Path(args.path), args.tracking_link, video_ids=video_ids)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())




