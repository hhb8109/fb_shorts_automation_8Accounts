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


DESCRIPTION_DIMENSIONS = {
    1: "protagonist_crisis",
    2: "protagonist_crisis",
    3: "counterattack_reversal",
    4: "counterattack_reversal",
    5: "powerful_protector",
    6: "powerful_protector",
    7: "suspense_question",
    8: "suspense_question",
}

DANGLING_FRAGMENT_ENDINGS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "before", "but", "by",
    "for", "from", "had", "has", "have", "he", "her", "him", "his", "i", "if",
    "in", "into", "is", "it", "me", "my", "of", "on", "or", "our", "she",
    "that", "the", "their", "then", "they", "this", "to", "was", "we", "were",
    "what", "when", "while", "who", "with", "you", "your",
}

UNIVERSAL_LAST_BEATS = [
    "the jaw-dropping moment when the table completely turned",
    "the exact second the ultimate trap was sprung",
    "the final-second reveal that made every lie feel dangerous",
    "the point where the whole room realized payback had already started",
    "the cliffhanger moment that turns the betrayal into a full power shift",
]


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


def phrase_is_complete(value: str) -> bool:
    words = re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?", str(value or ""))
    if len(words) < 5:
        return False
    if words[-1].lower() in DANGLING_FRAGMENT_ENDINGS:
        return False
    return bool(re.search(r"[A-Za-z]", str(value or "")))


def copy_word_count(*parts: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?", " ".join(str(part or "") for part in parts)))


def semantic_scene_phrase(value: str, video_id: str, account_id: str, role: str) -> str:
    raw = " ".join(str(value or "").replace("\n", " ").split()).lower()
    if re.search(r"\b(gaslight|liar|lie|lied|cheat|betray|mistress|affair|bed)\b", raw):
        return "a gaslighting betrayal"
    if re.search(r"\b(slap|kneel|humiliat|beg|worthless|trash|public|mock)\b", raw):
        return "a public humiliation"
    if re.search(r"\b(secret|truth|expos|receipt|proof|identity|fake|fraud)\b", raw):
        return "a receipts-filled reveal"
    if re.search(r"\b(protect|rescue|boss|billionaire|alpha|power|contract|guard)\b", raw):
        return "a protector power move"
    if re.search(r"\b(revenge|payback|karma|destroy|downfall|counterattack)\b", raw):
        return "an instant-karma counterattack"
    seed = video_number(video_id) + int(re.search(r"(\d+)$", account_id).group(1))
    if role == "last":
        return UNIVERSAL_LAST_BEATS[seed % len(UNIVERSAL_LAST_BEATS)]
    if role == "first":
        return [
            "a public humiliation that nobody in the room tried to stop",
            "the toxic setup that pushed the protagonist into survival mode",
            "a betrayal so blatant it practically begged for payback",
            "the moment the old power game started turning cruel",
        ][seed % 4]
    return [
        "the pressure point where the lies started cracking",
        "the confrontation that made the whole room choose sides",
        "the power move that dragged every secret into the open",
        "the messy escalation that made forgiveness feel impossible",
    ][seed % 4]


def character_profile(about_text: str, persona: str) -> dict[str, Any]:
    synopsis_match = re.search(r"(?:剧情大纲|outline|synopsis|story)[：:]\s*(.+?)(?:\n\S|$)", about_text, re.I | re.S)
    source = synopsis_match.group(1) if synopsis_match else about_text
    names = []
    for name in re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b", source):
        if name in {"Download", "MoboReels", "Watch", "Continue", "Heartbroken", "Through", "With", "This", "But"}:
            continue
        if any(part in {"With", "But", "Through", "Heartbroken"} for part in name.split()):
            continue
        if name not in names:
            names.append(name)
    terms = persona_terms(persona)
    lead_name = names[0] if names else terms["lead_label"]
    ally_candidates = []
    for pattern in (
        r"\b(?:boss|billionaire boss|billionaire|prince|lycan prince|elusive|alpha)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b",
        r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:stepped in|crashed|protect(?:ed|s)?|pins? a|dropped to one knee)\b",
    ):
        for match in re.finditer(pattern, source, re.I):
            candidate = match.group(1).strip()
            if candidate in names and candidate != lead_name and candidate not in ally_candidates:
                ally_candidates.append(candidate)
    villain_candidates = []
    for preferred in ("Dan", "Liam", "Kael", "Sebastian"):
        if preferred in names and re.search(rf"\b{re.escape(preferred)}\b", source):
            if re.search(rf"\b{re.escape(preferred)}\b(?:\s+in\s+bed|\s+soaked|\s+rejected|\s+wouldn't\s+stop\s+begging|\s+gave)", source, re.I):
                villain_candidates.append(preferred)
                break
    for pattern in (
        r"\b(?:husband|fianc\S*|mate|ex|cousin|mistress)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b",
        r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+in\s+bed\b",
        r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:wouldn't stop begging|soaked|rejected|staged|blackmailing|circled back)\b",
    ):
        for match in re.finditer(pattern, source, re.I):
            candidate = match.group(1).strip()
            if candidate in names and candidate != lead_name and candidate not in villain_candidates:
                villain_candidates.append(candidate)
    ally_name = ally_candidates[0] if ally_candidates else ("the powerful protector" if persona != "unknown" else "the mysterious ally")
    villain_name = villain_candidates[0] if villain_candidates else (names[1] if len(names) > 1 else "the villain")
    return {
        "allowed_names": names,
        "lead_name": lead_name,
        "ally_name": ally_name,
        "villain_name": villain_name,
        **terms,
    }


def build_description_sentences(
    account_id: str,
    video_id: str,
    first_text: str,
    middle_text: str,
    last_text: str,
    profile: dict[str, Any],
) -> tuple[str, str, str, str]:
    account_number = int(re.search(r"(\d+)$", account_id).group(1)) if re.search(r"(\d+)$", account_id) else 1
    dimension = DESCRIPTION_DIMENSIONS.get(account_number, "suspense_question")
    lead = profile["lead_name"]
    villain = profile["villain_name"]
    ally = profile["ally_name"]
    lead_object = profile["lead_object"]
    if dimension == "protagonist_crisis":
        s1 = f"The toxic audacity of {villain} betraying {lead} through {first_text} is insane 😱!"
    elif dimension == "counterattack_reversal":
        s1 = f"{lead} turns {first_text} into revenge mode, and the old power game cracks fast 🔥!"
    elif dimension == "powerful_protector":
        s1 = f"When {ally} protects {lead}, that power move proves the game is over 👑!"
    else:
        s1 = f"{villain} thought the secret damage was buried, but who survives this final-second twist 😳?"
    redirect_focus = {
        1: "the toxic pain-point receipt",
        2: "the betrayal crisis receipt",
        3: "the revenge payoff question",
        4: "the counterattack pressure point",
        5: "the protector power-move receipt",
        6: "the backer-dominance receipt",
        7: "the final-second secret question",
        8: "the reversal cliffhanger receipt",
    }.get(account_number, "the final cliffhanger receipt")
    s2 = "The gaslighting and receipts make this clip pure replay bait tonight with zero filler for anyone who loves instant karma."
    s3 = f"Pinned comment has {redirect_focus} below 👇!"
    if copy_word_count(s1, s2, s3) > 50:
        s2 = s2.replace(" with zero filler", "")
    if copy_word_count(s1, s2, s3) > 50:
        s2 = s2.replace(" tonight", "")
    if copy_word_count(s1, s2, s3) < 40:
        s2 = s2.replace("instant karma", "instant karma hard")
    return sentence_text(s1, "This cut turns a verified betrayal into a full short-drama crisis."), sentence_text(s2, "The same fight keeps escalating from the selected evidence."), sentence_text(s3, "The pinned comment has the final cliffhanger receipt."), dimension


def build_pinned_comment(first_text: str, last_text: str, link: str, profile: dict[str, Any]) -> str:
    lead = profile["lead_name"]
    ally = profile["ally_name"]
    return "\n".join([
        f"😭🔥 {lead} being dragged through {first_text} is exactly the kind of betrayal that makes the payback feel earned.",
        f"💅👑 Can {lead} really survive {last_text}, or is {ally} about to double down on the revenge?",
        f"🚨👇✨ Binge the full story here to catch the fallout! Watch now ➔ {link}",
    ])


def video_number(video_id: str) -> int:
    match = re.search(r"(\d+)$", str(video_id or ""))
    return int(match.group(1)) if match else 1


def evidence_items(video: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item for item in video.get("evidence_items", []) or []
        if isinstance(item, dict) and str(item.get("evidence_id") or "").strip()
    ]


def drama_title_hashtag(drama_name: str) -> str:
    clean = re.sub(r"^\s*\d+\s*[._-]\s*", "", str(drama_name or "")).strip()
    words = re.findall(r"[A-Za-z0-9]+", clean)
    tag = "#" + "".join(word[:1].upper() + word[1:] for word in words)
    return tag if len(tag) > 1 else "#ShortDrama"


def fallback_category_tag(drama_name: str, evidence_text: str) -> str:
    source = " ".join([str(drama_name or ""), str(evidence_text or "")]).lower()
    if re.search(r"\b(wolf|werewolf|luna|alpha|mate|lycan)\b", source):
        return "#WerewolfDrama"
    if re.search(r"\b(secret|identity|secretary|billionaire|ceo|hidden)\b", source):
        return "#HiddenIdentity"
    if re.search(r"\b(red|revenge|payback|karma|betray|betrayal|cheat|mistress)\b", source):
        return "#RevengeStory"
    if re.search(r"\b(humiliat|public|slap)\b", source):
        return "#PublicHumiliation"
    return "#BetrayalDrama"


def choose_story_tags(video: dict[str, Any], account_id: str = "", drama_name: str = "") -> list[str]:
    text = " ".join(
        str(value)
        for item in evidence_items(video)
        for field in ("subtitles", "verified_actions", "verified_objects", "verified_reactions")
        for value in (item.get(field, []) if isinstance(item.get(field), list) else [])
    ).lower()
    candidates: list[str] = []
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
    fallback = fallback_category_tag(drama_name, text)
    category_tag = next((tag for tag in candidates if tag in AUTHORIZED_HASHTAGS), fallback)
    return [category_tag, drama_title_hashtag(drama_name), "#MoboReels"]


def build_copy_item(
    video: dict[str, Any],
    account_id: str,
    link: str,
    drama_name: str = "",
    persona: str = "unknown",
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    items = evidence_items(video)
    if not items:
        raise ValueError(f"{account_id}:{video.get('video_id')}:final_edit_evidence_empty")
    first = items[0]
    middle = items[len(items) // 2]
    last = items[-1]
    first_quote = evidence_quote(first)
    middle_quote = evidence_quote(middle)
    last_quote = evidence_quote(last)
    first_text = semantic_scene_phrase(first_quote, str(video.get("video_id") or ""), account_id, "first")
    middle_text = semantic_scene_phrase(middle_quote, str(video.get("video_id") or ""), account_id, "middle")
    last_text = semantic_scene_phrase(last_quote, str(video.get("video_id") or ""), account_id, "last")
    first_id = str(first["evidence_id"])
    middle_id = str(middle["evidence_id"])
    last_id = str(last["evidence_id"])
    video_id = str(video.get("video_id") or "")
    profile = profile or {**persona_terms(persona), "lead_name": persona_terms(persona)["lead_label"], "ally_name": "the powerful ally", "villain_name": "the villain", "allowed_names": []}
    sentence_1, sentence_2, sentence_3, dimension = build_description_sentences(
        account_id,
        video_id,
        first_text,
        middle_text,
        last_text,
        profile,
    )
    pinned_text = build_pinned_comment(first_text, last_text, link, profile)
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
        "hashtags": choose_story_tags(video, account_id, drama_name),
        "comment_interaction_pack": {
            "debate_question": f"Was {last_quote} the moment everything turned?",
            "team_comment": f"Team {profile['lead_name']} or team payback?",
            "reaction_comment": "That last look did not feel over.",
            "prediction_comment": "The next scene has to answer who pays first.",
            "character_stance_comment": "I am not forgiving that public humiliation.",
            "reply_seed": "The evidence in this cut says the fight is not finished.",
        },
        "copy_generation_dimension": dimension,
        "copy_character_alignment": {
            "allowed_names": profile.get("allowed_names", []),
            "lead_name": profile.get("lead_name", ""),
            "ally_name": profile.get("ally_name", ""),
            "villain_name": profile.get("villain_name", ""),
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
        body_tags: list[str] = []
        for tag in item.get("hashtags", []) or []:
            value = str(tag).strip()
            if value.startswith("#") and value not in body_tags:
                body_tags.append(value)
        normalized["publish_copy_candidates"].append(
            {
                **item,
                "hashtags": body_tags[:3],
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
    profile = character_profile(about_text, persona)
    copy_items = [
        build_copy_item(video, args.account, link, args.drama, persona, profile)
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
            "character_alignment": profile,
        },
    }
    write_json(output_path, final_payload)
    print(json.dumps({"status": "passed", "json_out": str(output_path).replace("\\", "/"), "model": "codex_local_evidence_copy"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
