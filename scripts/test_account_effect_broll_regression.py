#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from formal_jianying_dedupe import (
    EIGHT_ACCOUNT_OVERLAY_PROFILES,
    REMOVED_LEGACY_EFFECT_RESOURCE_IDS,
    apply_and_validate_account_effects,
    effect_specs_for_account,
    overlay_files,
    select_overlay,
)
from deliver_accounts import (
    _load_account_effect_bundle_enabled,
    _load_dedupe_pool_enabled,
)


ROOT = Path(__file__).resolve().parents[1]
ACCOUNT_RULES = ROOT / "configs" / "account_dedupe_subtitle_filter_rules.json"
EXPECTED_BORDER_IDS = {
    1: "7021795690149843463",
    2: "7005090271696261640",
    3: "7008413208721494559",
    4: "7039331384183230989",
    5: "7020407234798555655",
    6: "6974602583411266079",
    7: "6981339244547543560",
    8: "7000312634574639653",
}
EXPECTED_OPACITY = {
    1: 0.015,
    2: 0.015,
    3: 0.015,
    4: 0.015,
    5: 0.015,
    6: 0.015,
    7: 0.015,
    8: 0.015,
}


def main() -> int:
    cases: list[dict[str, object]] = []
    cases.append(
        {
            "name": "active_bom_json_rules_enable_broll_and_effect_bundle",
            "ok": _load_dedupe_pool_enabled()
            and _load_account_effect_bundle_enabled(),
        }
    )
    rules = json.loads(ACCOUNT_RULES.read_text(encoding="utf-8-sig"))
    groups = rules.get("account_groups", [])
    cases.append(
        {
            "name": "eight_account_border_groups_exist",
            "ok": len(groups) == 8
            and sorted(int(group["accounts"][0]) for group in groups) == list(range(1, 9)),
        }
    )

    files = overlay_files()
    cases.append(
        {
            "name": "eight_stable_broll_files_exist",
            "ok": [path.name for path in files] == [f"{index}.mp4" for index in range(1, 9)],
            "files": [str(path).replace("\\", "/") for path in files],
        }
    )

    for account_index in range(1, 9):
        specs = effect_specs_for_account(account_index)
        resource_ids = [str(item["resource_id"]) for item in specs]
        selected, pool_index, _ = select_overlay("fixture", account_index, "01_part1_hook")
        cases.append(
            {
                "name": f"account_{account_index:02d}_mapping",
                "ok": (
                    len(specs) == 4
                    and resource_ids[-1] == EXPECTED_BORDER_IDS[account_index]
                    and not REMOVED_LEGACY_EFFECT_RESOURCE_IDS.intersection(resource_ids)
                    and selected.name == f"{account_index}.mp4"
                    and pool_index == account_index - 1
                    and float(EIGHT_ACCOUNT_OVERLAY_PROFILES[account_index]["overlay_opacity"])
                    == EXPECTED_OPACITY[account_index]
                ),
                "effect_resource_ids": resource_ids,
                "selected_overlay": str(selected).replace("\\", "/"),
                "opacity": EIGHT_ACCOUNT_OVERLAY_PROFILES[account_index]["overlay_opacity"],
            }
        )

        with tempfile.TemporaryDirectory(prefix=f"account_effect_{account_index:02d}_") as tmp:
            draft_path = Path(tmp)
            payload = {
                "duration": 10_000_000,
                "materials": {"video_effects": []},
                "tracks": [],
            }
            (draft_path / "draft_info.json").write_text(
                json.dumps(payload),
                encoding="utf-8",
            )
            validation = apply_and_validate_account_effects(
                draft_path,
                account_index,
                require_overlay=False,
            )
            cases.append(
                {
                    "name": f"account_{account_index:02d}_draft_patch",
                    "ok": validation.get("status") == "passed"
                    and validation.get("effect_count") == 4
                    and validation.get("effect_track_count") == 4
                    and validation.get("account_border_effect", {}).get("resource_id")
                    == EXPECTED_BORDER_IDS[account_index],
                    "validation": validation,
                }
            )

    failed = [case["name"] for case in cases if not case.get("ok")]
    result = {
        "status": "passed" if not failed else "failed",
        "failed_cases": failed,
        "cases": cases,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
