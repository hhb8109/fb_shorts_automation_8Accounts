#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_publish_copy_structure import validate_new_block  # noqa: E402

TRACKING = "https://eng.moboreels.com/test/GOOD"
VIDEO_ID = "04_long_conversion_preview"

GOOD_BLOCK = f"""{VIDEO_ID}

## Video Description
✅Watch👉{TRACKING}
Sebastian really carried Violet out like a hero while Olivia was still bleeding under that church rubble 😡!
Then this ignored wife stopped begging, exposed the fake-saint mistress, and made the whole Miller room choke on the truth.
The pinned comment has the church-collapse betrayal that made everyone pick sides.

#ToxicHusband #FaceSlap #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
After that final-second rescue, who still thinks Sebastian can talk his way out of choosing Violet? 😭🔥
That was not love, that was public humiliation with dust and blood on top. 🩸💥

🚨 Binge the full uncut betrayal here 👇✨
🔗 {TRACKING}
""".splitlines()

BAD_FIXED_CTA = f"""{VIDEO_ID}

## Video Description
✅Watch👉{TRACKING}
Olivia finally stops begging after the church betrayal.
Sebastian chose Violet while his wife was bleeding under rubble.
Link in the pinned comment below 👇

#ToxicHusband #FaceSlap #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
I screamed when he chose Violet again 😭
{TRACKING}
""".splitlines()

BAD_RAW_MARKER = f"""{VIDEO_ID}

## Video Description
✅Watch👉{TRACKING}
Olivia finally stops begging after the church betrayal.
Sebastian chose Violet while his wife was bleeding under rubble.
The pinned comment has Olivia's dust-covered divorce moment.

#ToxicHusband #FaceSlap #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
account_01 reaction: I screamed when he chose Violet again 😭
{TRACKING}
""".splitlines()

BAD_GENERIC = f"""{VIDEO_ID}

## Video Description
✅Watch👉{TRACKING}
Olivia finally stops begging after the church betrayal.
Sebastian chose Violet while his wife was bleeding under rubble.
The pinned comment has the twist everyone is waiting for.

#ToxicHusband #FaceSlap #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
I screamed when he chose Violet again 😭
{TRACKING}
""".splitlines()

BAD_MALE_PERSONA_HEROINE = f"""short_001

## Video Description
✅Watch👉{TRACKING}
The Heroine finally breaks the chain after the alpha calls her weak.
Then her wolf power turns the room toxic before the last stare freezes everyone.
The pinned comment has the collar reveal that made the pack pick sides.

#WerewolfDrama #AlphaMale #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
After that final-second collar reveal, who still thinks the pack can control him? 😭🔥
That public chain scene already made the betrayal impossible to dodge. 🐺💥

🚨 Binge the full uncut betrayal here 👇✨
🔗 {TRACKING}
""".splitlines()

BAD_PINNED_OPENING = f"""short_001

## Video Description
✅Watch👉{TRACKING}
The male lead snaps the chain while the alpha court watches.
His hidden power turns the room toxic before the last stare freezes everyone.
The pinned comment has the collar reveal that made the pack pick sides.

#WerewolfDrama #AlphaMale #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
That last beat is nasty: the collar drops in front of the whole pack 😭🔥
That public chain scene already made the betrayal impossible to dodge. 🐺💥

🚨 Binge the full uncut betrayal here 👇✨
🔗 {TRACKING}
""".splitlines()


def check_case(
    name: str,
    block: list[str],
    should_pass: bool,
    expected_issue_fragment: str = "",
    video_id: str = VIDEO_ID,
    drama_title: str = "",
    outline: str = "",
) -> dict:
    issues, _copy = validate_new_block(video_id, block, TRACKING, drama_title, outline)
    passed = not issues
    ok = passed == should_pass and (not expected_issue_fragment or any(expected_issue_fragment in issue for issue in issues))
    return {"name": name, "ok": ok, "passed": passed, "issues": issues}


def run() -> dict:
    contract = json.loads((ROOT / "configs" / "formal_production_contract.json").read_text(encoding="utf-8"))
    deliver_source = (ROOT / "scripts" / "deliver_accounts.py").read_text(encoding="utf-8-sig")
    cases = [
        check_case("good_emoji_gossip_copy_passes", GOOD_BLOCK, True),
        check_case("fixed_cta_template_fails", BAD_FIXED_CTA, False, "fixed_pinned_comment_redirect_template_forbidden"),
        check_case("raw_marker_fails", BAD_RAW_MARKER, False, "raw_internal_marker"),
        check_case("generic_redirect_fails", BAD_GENERIC, False, "generic_pinned_comment_redirect_forbidden"),
        check_case(
            "male_or_bl_persona_rejects_heroine_pronouns",
            BAD_MALE_PERSONA_HEROINE,
            False,
            "persona_gender_mismatch_for_male_or_bl_lead",
            video_id="short_001",
            drama_title="The First Male Luna Rose From Chains",
            outline="A BL werewolf drama about a first male luna who rises from chains.",
        ),
        check_case(
            "mechanical_pinned_opening_fails",
            BAD_PINNED_OPENING,
            False,
            "pinned_comment_mechanical_opening_forbidden",
            video_id="short_001",
            drama_title="The First Male Luna Rose From Chains",
            outline="A BL werewolf drama about a first male luna who rises from chains.",
        ),
        {
            "name": "copy_only_repair_revalidates_previous_passed_description",
            "ok": contract["copy_only_repair_contract"]["must_revalidate_current_publish_copy_against_active_contract_even_when_previous_video_qa_passed"]
            and contract["copy_only_repair_contract"]["previous_passed_video_qa_must_not_skip_copy_repair_when_active_publish_copy_rules_fail"]
            and "current_publish_validation = validate_selected_publish_copy_structure" in deliver_source
            and "final_copy_persona_stale" in deliver_source
            and "final_copy_pinned_opening_not_question" in deliver_source
            and "copy_only_repair\": {\"status\": \"skipped_already_passed\"}" in deliver_source,
            "passed": True,
            "issues": [],
        },
    ]
    return {"status": "passed" if all(c["ok"] for c in cases) else "failed", "cases": cases}


def main() -> int:
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "passed" else 1

if __name__ == "__main__":
    raise SystemExit(main())


