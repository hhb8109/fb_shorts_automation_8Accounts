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
When Alistair steps in to protect Olivia, that power move makes the whole Miller room freeze! 👑
The gaslighting, receipts, and messy confrontation make this clip absolute short-drama replay bait for anyone who loves instant karma.
Dropping the church-collapse betrayal receipt in the pinned comment below!👇

#ToxicHusband #FaceSlap #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
😭🔥 Olivia getting left under that church rubble is exactly why this betrayal feels unforgivable.
💅👑 Can Olivia survive the final-second rescue, or is Sebastian about to make the fallout even worse?
🚨👇✨ Binge the full story here to catch the fallout! Watch now ➔ {TRACKING}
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

BAD_BROKEN_DIALOGUE = f"""short_001

## Video Description
✅Watch👉{TRACKING}
The toxic audacity of Dan pushing betrayal while Blair is trapped in I didn't know makes the whole cut feel personal.
The cut escalates through the confrontation that made the whole room choose sides, then swerves into the final-second reveal that made every lie feel dangerous.
The pinned comment breaks down why the final-second reveal is the cliffhanger everyone should be arguing about.

#BetrayalDrama #HiddenIdentity #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
😭🔥 Blair getting dragged through I didn't know is exactly why this betrayal feels unforgivable.
💅👑 Can Blair survive the final-second reveal, or is Roman about to double down on revenge?
🚨👇✨ Binge the full story here to catch the fallout! Watch now ➔ {TRACKING}
""".splitlines()

BAD_ACCOUNT_DIMENSION = f"""short_001

## Video Description
✅Watch👉{TRACKING}
The toxic audacity of Dan pushing betrayal while Blair is trapped in public humiliation makes the whole cut feel personal.
The cut escalates through the confrontation that made the whole room choose sides, then swerves into the final-second reveal that made every lie feel dangerous.
The pinned comment breaks down why the final-second reveal is the cliffhanger everyone should be arguing about.

#BetrayalDrama #HiddenIdentity #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
😭🔥 Blair getting dragged through public humiliation is exactly why this betrayal feels unforgivable.
💅👑 Can Blair survive the final-second reveal, or is Roman about to double down on revenge?
🚨👇✨ Binge the full story here to catch the fallout! Watch now ➔ {TRACKING}
""".splitlines()

BAD_OVERSTATED_EPISODES = f"""short_001

## Video Description
✅Watch👉{TRACKING}
The toxic audacity of Dan betraying Blair through public humiliation is insane 😱!
The gaslighting and receipts make this clip pure replay bait tonight with zero filler for anyone who loves instant karma.
Pinned comment has the betrayal crisis receipt below 👇!

#BetrayalDrama #HiddenIdentity #ShortDrama #DramaReels #MiniSeries

## Pinned Comment
😭🔥 Blair getting dragged through public humiliation is exactly why this betrayal feels unforgivable.
💅👑 Can Blair survive the final-second reveal, or is Roman about to double down on revenge?
🚨👇✨ Binge the full episodes 4-100 here to find out! Watch now ➔ {TRACKING}
""".splitlines()


def check_case(
    name: str,
    block: list[str],
    should_pass: bool,
    expected_issue_fragment: str = "",
    video_id: str = VIDEO_ID,
    drama_title: str = "",
    outline: str = "",
    account_id: str = "",
) -> dict:
    issues, _copy = validate_new_block(video_id, block, TRACKING, drama_title, outline, account_id=account_id)
    passed = not issues
    ok = passed == should_pass and (not expected_issue_fragment or any(expected_issue_fragment in issue for issue in issues))
    return {"name": name, "ok": ok, "passed": passed, "issues": issues}


def run() -> dict:
    contract = json.loads((ROOT / "configs" / "formal_production_contract.json").read_text(encoding="utf-8"))
    deliver_source = (ROOT / "scripts" / "deliver_accounts.py").read_text(encoding="utf-8-sig")
    cases = [
        check_case("good_emoji_gossip_copy_passes", GOOD_BLOCK, True, account_id="account_05"),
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
            account_id="account_03",
        ),
        check_case(
            "mechanical_pinned_opening_fails",
            BAD_PINNED_OPENING,
            False,
            "pinned_comment_mechanical_opening_forbidden",
            video_id="short_001",
            drama_title="The First Male Luna Rose From Chains",
            outline="A BL werewolf drama about a first male luna who rises from chains.",
            account_id="account_07",
        ),
        check_case(
            "broken_dialogue_fingerprint_fails",
            BAD_BROKEN_DIALOGUE,
            False,
            "broken_dialogue_fingerprint_forbidden",
            video_id="short_001",
            drama_title="His Secretary By Day, His Secret By Night",
            outline="Blair discovers Dan and Laura before Roman protects her from the office scandal.",
            account_id="account_01",
        ),
        check_case(
            "account_dimension_mismatch_fails",
            BAD_ACCOUNT_DIMENSION,
            False,
            "description_first_sentence_wrong_account_dimension_counterattack",
            video_id="short_001",
            drama_title="His Secretary By Day, His Secret By Night",
            outline="Blair discovers Dan and Laura before Roman protects her from the office scandal.",
            account_id="account_03",
        ),
        check_case(
            "overstated_episode_range_fails",
            BAD_OVERSTATED_EPISODES,
            False,
            "pinned_comment_overstated_episode_range_forbidden",
            video_id="short_001",
            drama_title="His Secretary By Day, His Secret By Night",
            outline="Blair discovers Dan and Laura before Roman protects her from the office scandal.",
            account_id="account_01",
        ),
        {
            "name": "copy_only_repair_revalidates_previous_passed_description",
            "ok": contract["copy_only_repair_contract"]["must_revalidate_current_publish_copy_against_active_contract_even_when_previous_video_qa_passed"]
            and contract["copy_only_repair_contract"]["previous_passed_video_qa_must_not_skip_copy_repair_when_active_publish_copy_rules_fail"]
            and "current_publish_validation = validate_selected_publish_copy_structure" in deliver_source
            and "final_copy_persona_stale" in deliver_source
            and "pinned_comment_protocol_issues" in deliver_source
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


