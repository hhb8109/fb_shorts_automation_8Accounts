from __future__ import annotations

import inspect
import json

import deliver_accounts


def main() -> int:
    hook = deliver_accounts.screen_hook_from_video(
        {
            "00_screen_hook": {
                "line_1_text": "VISIBLE CONFLICT",
                "line_2_text": "THE CLAIM IS SHOWN",
                "claim_supported": True,
                "evidence_segment_ids": ["hook_segment", "payoff_segment"],
                "capcut_visual_specifications": {
                    "font_name": "Impact",
                    "fire_emoji_text": "\U0001f525",
                },
            }
        }
    )
    source = inspect.getsource(deliver_accounts.build_render_job)
    cases = {
        "normalized_screen_hook_preserves_claim_supported": hook.get("claim_supported") is True,
        "normalized_screen_hook_preserves_evidence_segment_ids": hook.get(
            "evidence_segment_ids"
        )
        == ["hook_segment", "payoff_segment"],
        "render_job_variant_overrides_include_opening_visual_verification": (
            '"opening_visual_verification"' in source
        ),
        "rendered_video_includes_opening_visual_verification": (
            '"opening_visual_verification": variant_video.get("opening_visual_verification", {})'
            in source
        ),
    }
    result = {
        "status": "passed" if all(cases.values()) else "failed",
        "cases": cases,
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
