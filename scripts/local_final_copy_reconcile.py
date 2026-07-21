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


def evidence_items(video: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item for item in video.get("evidence_items", []) or []
        if isinstance(item, dict) and str(item.get("evidence_id") or "").strip()
    ]


def choose_story_tags(video: dict[str, Any]) -> list[str]:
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
        ("wolf", "#WerewolfRomance"),
        ("luna", "#FatedMates"),
        ("power", "#PowerReversal"),
        ("karma", "#InstantKarma"),
        ("ceo", "#SecretBillionaire"),
    ]
    for keyword, tag in keyword_tags:
        if keyword in text and tag in AUTHORIZED_HASHTAGS and tag not in candidates:
            candidates.append(tag)
    for tag in ("#WerewolfRomance", "#FatedMates", "#HiddenIdentity", "#PowerReversal", "#PublicHumiliation"):
        if tag in AUTHORIZED_HASHTAGS and tag not in candidates:
            candidates.append(tag)
        if len(candidates) >= 3:
            break
    tail = industry_hashtag_tail()
    return [tag for tag in candidates[:7] if tag not in tail] + tail


def build_copy_item(video: dict[str, Any], account_id: str, link: str) -> dict[str, Any]:
    items = evidence_items(video)
    if not items:
        raise ValueError(f"{account_id}:{video.get('video_id')}:final_edit_evidence_empty")
    first = items[0]
    middle = items[len(items) // 2]
    last = items[-1]
    first_quote = evidence_quote(first)
    middle_quote = evidence_quote(middle)
    last_quote = evidence_quote(last)
    first_id = str(first["evidence_id"])
    middle_id = str(middle["evidence_id"])
    last_id = str(last["evidence_id"])
    video_id = str(video.get("video_id") or "")
    angle = str(video.get("account_angle") or "this cut").replace("_", " ")
    sentence_1 = sentence_text(
        f"This {angle} cut opens on {first_quote}",
        "This cut opens on a verified confrontation.",
    )
    sentence_2 = sentence_text(
        f"Then {middle_quote} pushes the same fight toward {last_quote}",
        "The same fight keeps escalating from the selected evidence.",
    )
    sentence_3 = sentence_text(
        f"Drop your verdict in the pinned comment after that final {last_quote}",
        "Drop your verdict in the pinned comment after that final cliffhanger.",
    )
    emotion, context, cta, verb = EMOTION_BY_ACCOUNT.get(account_id, EMOTION_BY_ACCOUNT["account_01"])
    pinned_text = (
        f"{emotion} That last beat is nasty: {last_quote}\n"
        f"{context} The earlier evidence already made this conflict impossible to ignore.\n"
        f"{cta} {verb} the full episode here: {link}"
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
        "hashtags": choose_story_tags(video),
        "comment_interaction_pack": {
            "debate_question": f"Was {last_quote} the moment everything turned?",
            "team_comment": "Team her or team payback?",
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
                "hashtags": body_tags[:7] + tail,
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
    copy_items = [
        build_copy_item(video, args.account, link)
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
        },
    }
    write_json(output_path, final_payload)
    print(json.dumps({"status": "passed", "json_out": str(output_path).replace("\\", "/"), "model": "codex_local_evidence_copy"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
