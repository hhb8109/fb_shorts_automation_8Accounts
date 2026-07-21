#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def normalized_anchor(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def evidence_corpus(item: dict[str, Any]) -> str:
    values: list[str] = []
    for field in (
        "subtitles",
        "verified_characters",
        "verified_objects",
        "verified_actions",
        "verified_reactions",
    ):
        raw = item.get(field, [])
        if isinstance(raw, list):
            values.extend(str(value) for value in raw if str(value).strip())
    return normalized_anchor(" ".join(values))


def validate_quote_anchors(
    prefix: str,
    label: str,
    quotes: Any,
    evidence_ids: Any,
    evidence_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    issues: list[str] = []
    if not isinstance(quotes, list) or not quotes:
        return [f"{prefix}:{label}_evidence_quotes_missing"]
    selected = [evidence_by_id.get(str(value)) for value in evidence_ids or []]
    corpus = " ".join(evidence_corpus(item) for item in selected if isinstance(item, dict))
    for quote in quotes:
        anchor = normalized_anchor(quote)
        if len(anchor.replace(" ", "")) < 3:
            issues.append(f"{prefix}:{label}_evidence_quote_too_short")
        elif anchor not in corpus:
            issues.append(f"{prefix}:{label}_evidence_quote_not_found:{anchor[:80]}")
    return issues


def validate_video_copy(copy_item: dict[str, Any], evidence_item: dict[str, Any]) -> list[str]:
    account_id = str(evidence_item.get("account_id", ""))
    video_id = str(evidence_item.get("video_id", ""))
    prefix = f"{account_id}:{video_id}"
    evidence_by_id = {
        str(item.get("evidence_id")): item
        for item in evidence_item.get("evidence_items", []) or []
        if isinstance(item, dict)
    }
    valid_ids = set(evidence_by_id)
    issues: list[str] = []
    description = copy_item.get("facebook_description")
    if isinstance(description, str):
        issues.append(f"{prefix}:structured_facebook_description_required")
        description = {}
    if not isinstance(description, dict):
        description = {}
    for index in (1, 2, 3):
        sentence = str(description.get(f"sentence_{index}", "")).strip()
        ids = description.get(f"sentence_{index}_evidence_ids")
        if not sentence:
            issues.append(f"{prefix}:sentence_{index}_missing")
        if not isinstance(ids, list) or not ids:
            issues.append(f"{prefix}:sentence_{index}_evidence_missing")
        else:
            unknown = [str(value) for value in ids if str(value) not in valid_ids]
            if unknown:
                issues.append(f"{prefix}:sentence_{index}_unknown_evidence:{','.join(unknown)}")
        issues.extend(
            validate_quote_anchors(
                prefix,
                f"sentence_{index}",
                description.get(f"sentence_{index}_evidence_quotes"),
                ids,
                evidence_by_id,
            )
        )
    pinned = copy_item.get("pinned_comment")
    if isinstance(pinned, str):
        issues.append(f"{prefix}:structured_pinned_comment_required")
        pinned = {}
    if not isinstance(pinned, dict):
        pinned = {}
    if not str(pinned.get("text", "")).strip():
        issues.append(f"{prefix}:pinned_comment_text_missing")
    pinned_ids = pinned.get("evidence_ids")
    if not isinstance(pinned_ids, list) or not pinned_ids:
        issues.append(f"{prefix}:pinned_comment_evidence_missing")
    else:
        unknown = [str(value) for value in pinned_ids if str(value) not in valid_ids]
        if unknown:
            issues.append(f"{prefix}:pinned_comment_unknown_evidence:{','.join(unknown)}")
    issues.extend(
        validate_quote_anchors(
            prefix,
            "pinned_comment",
            pinned.get("evidence_quotes"),
            pinned_ids,
            evidence_by_id,
        )
    )
    return issues


def validate(copy_payload: dict[str, Any], evidence_payload: dict[str, Any]) -> dict[str, Any]:
    evidence_by_pair = {
        (str(item.get("account_id")), str(item.get("video_id"))): item
        for item in evidence_payload.get("videos", []) or []
        if isinstance(item, dict)
    }
    issues: list[str] = []
    copy_items = copy_payload.get("publish_copy_candidates", []) or copy_payload.get("videos", []) or []
    found = set()
    for item in copy_items:
        if not isinstance(item, dict):
            continue
        pair = (str(item.get("account_id")), str(item.get("video_id")))
        evidence_item = evidence_by_pair.get(pair)
        if not evidence_item:
            issues.append(f"{pair[0]}:{pair[1]}:final_edit_evidence_missing")
            continue
        found.add(pair)
        issues.extend(validate_video_copy(item, evidence_item))
    for pair in sorted(set(evidence_by_pair) - found):
        issues.append(f"{pair[0]}:{pair[1]}:final_copy_missing")
    return {"status": "passed" if not issues else "failed", "issues": issues}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--copy", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args()
    copy_payload = json.loads(Path(args.copy).read_text(encoding="utf-8-sig"))
    evidence_payload = json.loads(Path(args.evidence).read_text(encoding="utf-8-sig"))
    result = validate(copy_payload, evidence_payload)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
