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

#ToxicHusband #MistressExposed #BetrayalDrama #FaceSlap #RevengeStory #PowerReversal #InstantKarma #ShortDrama #MiniSeries #BingeWatch #PlotTwist #MoboReels

## Pinned Comment
I almost threw my phone when Sebastian ran straight to Violet and left Olivia trapped in that collapsed church 😭🔥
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

#ToxicHusband #MistressExposed #BetrayalDrama #FaceSlap #RevengeStory #PowerReversal #InstantKarma #ShortDrama #MiniSeries #BingeWatch #PlotTwist #MoboReels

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

#ToxicHusband #MistressExposed #BetrayalDrama #FaceSlap #RevengeStory #PowerReversal #InstantKarma #ShortDrama #MiniSeries #BingeWatch #PlotTwist #MoboReels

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

#ToxicHusband #MistressExposed #BetrayalDrama #FaceSlap #RevengeStory #PowerReversal #InstantKarma #ShortDrama #MiniSeries #BingeWatch #PlotTwist #MoboReels

## Pinned Comment
I screamed when he chose Violet again 😭
{TRACKING}
""".splitlines()


def check_case(name: str, block: list[str], should_pass: bool, expected_issue_fragment: str = "") -> dict:
    issues, _copy = validate_new_block(VIDEO_ID, block, TRACKING)
    passed = not issues
    ok = passed == should_pass and (not expected_issue_fragment or any(expected_issue_fragment in issue for issue in issues))
    return {"name": name, "ok": ok, "passed": passed, "issues": issues}


def run() -> dict:
    cases = [
        check_case("good_emoji_gossip_copy_passes", GOOD_BLOCK, True),
        check_case("fixed_cta_template_fails", BAD_FIXED_CTA, False, "fixed_pinned_comment_redirect_template_forbidden"),
        check_case("raw_marker_fails", BAD_RAW_MARKER, False, "raw_internal_marker"),
        check_case("generic_redirect_fails", BAD_GENERIC, False, "generic_pinned_comment_redirect_forbidden"),
    ]
    return {"status": "passed" if all(c["ok"] for c in cases) else "failed", "cases": cases}


def main() -> int:
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "passed" else 1

if __name__ == "__main__":
    raise SystemExit(main())


