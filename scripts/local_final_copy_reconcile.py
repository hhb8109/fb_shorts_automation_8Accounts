#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from production_contract import industry_hashtag_tail
from validate_copy_evidence import validate as validate_copy_evidence
from validate_publish_copy_structure import AUTHORIZED_HASHTAGS

ROOT = Path(__file__).resolve().parents[1]
INBOX_ROOT = Path("D:/inbox_8Accounts")


EMOTION_BY_ACCOUNT = {
    "account_01": ("😭🔥", "💅👑", "🚨👇✨", "Binge"),
    "account_02": ("🤯😡", "💔🎬", "👉🔗🍿", "Watch"),
    "account_03": ("😱👑", "💼🔥", "🚨🔗✨", "Stream"),
    "account_04": ("😂💥", "💅🎬", "👇🍿✨", "Catch"),
    "account_05": ("🤯📄", "🧾💥", "🚨👉🔗", "Unlock"),
    "account_06": ("😡👑", "🍽️💼", "👇✨🔗", "Dive into"),
    "account_07": ("😭💔", "🩸🎬", "🚨🍿👉", "Feel"),
    "account_08": ("🤯🔥", "🎬💥", "👉🔗✨", "Jump into"),
}

DESCRIPTION_FRAMES = [
    (
        "This cut throws the first toxic receipt fast: {first}",
        "By the time {middle} crashes into {last}, the betrayal is already messy",
        "The pinned comment is where I am calling out why {last} turns the room toxic",
    ),
    (
        "Nobody in this toxic scene gets to look innocent after the opener: {first}",
        "{middle} makes the betrayal louder before {last} drops the real sting",
        "The pinned comment has my verdict on why {last} feels like instant karma",
    ),
    (
        "The opening humiliation makes the whole cut feel personal: {first}",
        "Then {middle} twists the betrayal until {last} becomes the messy part people replay",
        "The pinned comment is for everyone picking sides after {last}",
    ),
    (
        "This account's cut puts toxic audacity on screen immediately: {first}",
        "{middle} keeps the betrayal pressure up while {last} turns the ending into a problem",
        "The pinned comment has the messy detail in {last} that I cannot let slide",
    ),
    (
        "The drama opens like a toxic receipt, not a recap: {first}",
        "The tension jumps from {middle} to {last}, and that is where the betrayal gets dangerous",
        "The pinned comment is where {last} gets the reaction it deserves",
    ),
]

PINNED_FRAMES = [
    "{emotion} If the cut ends on {last}, what is {lead_subject} supposed to do next?\n{context} After {first}, that does not feel random at all.\n{cta} {verb} the full episode here: {link}",
    "{emotion} Be serious, how was anyone supposed to ignore {last}?\n{context} The setup already started with {first}, so the ending feels personal.\n{cta} {verb} the full episode here: {link}",
    "{emotion} When {last} lands in the final second, who still thinks this is over?\n{context} {first} was the warning sign, and nobody treated it like one.\n{cta} {verb} the full episode here: {link}",
    "{emotion} If {last} is the cliffhanger, which side is about to lose control?\n{context} You can trace the whole mess back to {first}.\n{cta} {verb} the full episode here: {link}",
    "{emotion} After that final-second hit, does {last} expose the lie or start the payback?\n{context} The earlier beat, {first}, makes the whole thing look worse.\n{cta} {verb} the full episode here: {link}",
]

MALE_OR_BL_PERSONA_PATTERN = re.compile(
    r"(?i)\b(bl|boys'? love|boy\s+love|male\s+luna|first\s+male\s+luna|"
    r"male\s+lead|male\s+protagonist|gay\s+romance|omega|alpha\s+king)\b"
)
FEMALE_LEAD_PERSONA_PATTERN = re.compile(r"(?i)\b(heroine|female\s+lead|female\s+protagonist|big\s+female\s+lead)\b")


def infer_publish_persona(drama_name: str, about_text: str) -> str:
    source = " ".join([str(drama_name or ""), str(about_text or "")])
    if MALE_OR_BL_PERSONA_PATTERN.search(source):
        return "male_or_bl_lead"
    if FEMALE_LEAD_PERSONA_PATTERN.search(source):
        return "female_lead"
    return "unknown"


def persona_terms(persona: str) -> dict[str, str]:
    if persona == "male_or_bl_lead":
        return {"lead_subject": "he", "lead_object": "him", "lead_label": "male lead"}
    if persona == "female_lead":
        return {"lead_subject": "she", "lead_object": "her", "lead_label": "heroine"}
    return {"lead_subject": "the protagonist", "lead_object": "the protagonist", "lead_label": "protagonist"}


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def tracking_link(about_text: str) -> str:
    match = re.search(r"https?://\S+", about_text)
    return match.group(0).rstrip(".,);]") if match else ""


def sentence_text(value: str, fallback: str) -> str:
    text = " ".join(str(value or "").replace("\n", " ").split()).strip()
    if not text:
        text = fallback
    text = text.strip(" ,;:")
    if not text:
        text = fallback
    if text[-1] not in ".!?":
        text += "."
    return text


def evidence_quote(item: dict[str, Any]) -> str:
    for field in ("subtitles", "verified_actions", "verified_reactions", "verified_objects", "verified_characters"):
        raw = item.get(field)
        if isinstance(raw, list):
            for value in raw:
                text = " ".join(str(value or "").split()).strip()
                if len(re.sub(r"[^A-Za-z0-9]", "", text)) >= 3:
                    return text
    return "Selected complete subtitle unit."


def quote_fragment(value: str, max_words: int = 12) -> str:
    text = " ".join(str(value or "").replace("\n", " ").split()).strip()
    text = re.sub(r"[.!?]+$", "", text).strip(" ,;:")
    words = text.split()
    if len(words) > max_words:
        text = " ".join(words[:max_words]).strip(" ,;:")
    return text or "the verified scene"


def video_number(video_id: str) -> int:
    match = re.search(r"(\d+)$", str(video_id or ""))
    return int(match.group(1)) if match else 1


def evidence_items(video: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item for item in video.get("evidence_items", []) or []
        if isinstance(item, dict) and str(item.get("evidence_id") or "").strip()
    ]


def choose_story_tags(video: dict[str, Any], account_id: str = "") -> list[str]:
    text = " ".join(
        str(value)
        for item in evidence_items(video)
        for field in ("subtitles", "verified_actions", "verified_objects", "verified_reactions")
        for value in (item.get(field, []) if isinstance(item.get(field), list) else [])
    ).lower()
    candidates = []
    keyword_tags = [
        ("betray", "#BetrayalDrama"),
        ("secret", "#HiddenIdentity"),
        ("revenge", "#RevengeStory"),
        ("truth", "#HiddenIdentity"),
        ("slap", "#FaceSlap"),
        ("humiliation", "#PublicHumiliation"),
        ("alpha", "#AlphaMale"),
        ("wolf", "#WerewolfDrama"),
        ("luna", "#FatedMates"),
        ("power", "#PowerReversal"),
        ("karma", "#InstantKarma"),
        ("ceo", "#SecretBillionaire"),
    ]
    for keyword, tag in keyword_tags:
        if keyword in text and tag in AUTHORIZED_HASHTAGS and tag not in candidates:
            candidates.append(tag)
    fallback_sets = [
        ("#WerewolfDrama", "#FatedMates"),
        ("#WerewolfRomance", "#AlphaMale"),
        ("#HiddenIdentity", "#PowerReversal"),
        ("#PublicHumiliation", "#MaleRegret"),
        ("#RevengeStory", "#InstantKarma"),
    ]
    account_number = int(re.search(r"(\d+)$", str(account_id or "1")).group(1)) if re.search(r"(\d+)$", str(account_id or "")) else 1
    fallback = fallback_sets[(account_number + video_number(str(video.get("video_id") or ""))) % len(fallback_sets)]
    for tag in fallback:
        if tag in AUTHORIZED_HASHTAGS and tag not in candidates:
            candidates.append(tag)
        if len(candidates) >= 2:
            break
    tail = industry_hashtag_tail()
    return [tag for tag in candidates[:2] if tag not in tail] + tail


def build_copy_item(video: dict[str, Any], account_id: str, link: str, persona: str = "unknown") -> dict[str, Any]:
    items = evidence_items(video)
    if not items:
        raise ValueError(f"{account_id}:{video.get('video_id')}:final_edit_evidence_empty")
    first = items[0]
    middle = items[len(items) // 2]
    last = items[-1]
    first_quote = evidence_quote(first)
    middle_quote = evidence_quote(middle)
    last_quote = evidence_quote(last)
    first_text = quote_fragment(first_quote)
    middle_text = quote_fragment(middle_quote)
    last_text = quote_fragment(last_quote)
    first_id = str(first["evidence_id"])
    middle_id = str(middle["evidence_id"])
    last_id = str(last["evidence_id"])
    video_id = str(video.get("video_id") or "")
    account_number = int(re.search(r"(\d+)$", account_id).group(1)) if re.search(r"(\d+)$", account_id) else 1
    frame_index = (account_number + video_number(video_id)) % len(DESCRIPTION_FRAMES)
    frame = DESCRIPTION_FRAMES[frame_index]
    format_values = {"first": first_text, "middle": middle_text, "last": last_text, **persona_terms(persona)}
    sentence_1 = sentence_text(frame[0].format(**format_values), "This cut opens on a verified confrontation.")
    sentence_2 = sentence_text(frame[1].format(**format_values), "The same fight keeps escalating from the selected evidence.")
    sentence_3 = sentence_text(frame[2].format(**format_values), "The pinned comment has the final cliffhanger receipt.")
    emotion, context, cta, verb = EMOTION_BY_ACCOUNT.get(account_id, EMOTION_BY_ACCOUNT["account_01"])
    pinned_text = PINNED_FRAMES[frame_index].format(
        emotion=emotion,
        context=context,
        cta=cta,
        verb=verb,
        link=link,
        first=first_text,
        last=last_text,
        **persona_terms(persona),
    )
    return {
        "account_id": account_id,
        "video_id": video_id,
        "facebook_description": {
            "sentence_1": sentence_1,
            "sentence_1_evidence_ids": [first_id],
            "sentence_1_evidence_quotes": [first_quote],
            "sentence_2": sentence_2,
            "sentence_2_evidence_ids": [middle_id, last_id],
            "sentence_2_evidence_quotes": [middle_quote, last_quote],
            "sentence_3": sentence_3,
            "sentence_3_evidence_ids": [last_id],
            "sentence_3_evidence_quotes": [last_quote],
        },
        "pinned_comment": {
            "text": pinned_text,
            "evidence_ids": [last_id, first_id],
            "evidence_quotes": [last_quote, first_quote],
        },
        "hashtags": choose_story_tags(video, account_id),
        "comment_interaction_pack": {
            "debate_question": f"Was {last_quote} the moment everything turned?",
            "team_comment": "Team protagonist or team payback?",
            "reaction_comment": "That last look did not feel over.",
            "prediction_comment": "The next scene has to answer who pays first.",
            "character_stance_comment": "I am not forgiving that public humiliation.",
            "reply_seed": "The evidence in this cut says the fight is not finished.",
        },
    }


def normalize_for_render_job(payload: dict[str, Any]) -> dict[str, Any]:
    normalized = {"publish_copy_candidates": []}
    for item in payload.get("publish_copy_candidates", []) or []:
        if not isinstance(item, dict):
            continue
        description = item.get("facebook_description") or {}
        if isinstance(description, dict):
            description_text = " ".join(
                str(description.get(f"sentence_{index}", "")).strip()
                for index in (1, 2, 3)
                if str(description.get(f"sentence_{index}", "")).strip()
            )
        else:
            description_text = str(description).strip()
        pinned = item.get("pinned_comment") or {}
        pinned_text = str(pinned.get("text", "")).strip() if isinstance(pinned, dict) else str(pinned).strip()
        tail = industry_hashtag_tail()
        body_tags: list[str] = []
        for tag in item.get("hashtags", []) or []:
            value = str(tag).strip()
            if value in AUTHORIZED_HASHTAGS and value not in tail and value not in body_tags:
                body_tags.append(value)
        normalized["publish_copy_candidates"].append(
            {
                **item,
                "hashtags": body_tags[:2] + tail,
                "facebook_description_text": description_text,
                "pinned_comment_text": pinned_text,
            }
        )
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate local final publish copy from locked final edit evidence.")
    parser.add_argument("--drama", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--normalize-existing", action="store_true")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    evidence_path = Path(args.evidence)
    evidence = load_json(evidence_path)
    evidence_sha256 = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
    output_path = Path(args.json_out) if args.json_out else ROOT / "render_jobs" / args.drama / args.account / "final_publish_copy.json"
    if args.normalize_existing:
        existing = load_json(output_path)
        validation = validate_copy_evidence(existing, evidence)
        if validation["status"] != "passed":
            raise RuntimeError("Existing local final-copy evidence validation failed: " + "; ".join(validation["issues"][:12]))
        existing["normalized"] = normalize_for_render_job(existing)
        existing["validation"] = validation
        existing.setdefault("model_provenance", {})["evidence_sha256"] = evidence_sha256
        existing["model_provenance"]["format_normalization_repaired"] = True
        write_json(output_path, existing)
        print(json.dumps({"status": "passed", "json_out": str(output_path).replace("\\", "/"), "mode": "normalize_existing"}, ensure_ascii=False))
        return 0

    about_path = INBOX_ROOT / args.drama / "about.txt"
    about_text = about_path.read_text(encoding="utf-8", errors="replace") if about_path.exists() else ""
    link = tracking_link(about_text)
    if not link:
        raise RuntimeError("Missing actual tracking link in about.txt")
    persona = infer_publish_persona(args.drama, about_text)
    copy_items = [
        build_copy_item(video, args.account, link, persona)
        for video in evidence.get("videos", []) or []
        if isinstance(video, dict) and str(video.get("account_id")) == args.account
    ]
    payload = {"publish_copy_candidates": copy_items}
    validation = validate_copy_evidence(payload, evidence)
    if validation["status"] != "passed":
        raise RuntimeError("Local final-copy evidence validation failed: " + "; ".join(validation["issues"][:12]))
    final_payload = {
        **payload,
        "normalized": normalize_for_render_job(payload),
        "validation": validation,
        "model_provenance": {
            "provider": "local_model",
            "model": "codex_local_evidence_copy",
            "generation_mode": "local_final_copy_reconciliation",
            "attempt_count": 1,
            "evidence_path": str(evidence_path).replace("\\", "/"),
            "evidence_sha256": evidence_sha256,
            "persona": persona,
        },
    }
    write_json(output_path, final_payload)
    print(json.dumps({"status": "passed", "json_out": str(output_path).replace("\\", "/"), "model": "codex_local_evidence_copy"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
