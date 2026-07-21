#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from storage_profile import get_storage_profile, read_config, set_active_profile


def ensure_local_dirs(profile: dict) -> None:
    for key in ["inbox_root", "output_root", "output_matrix_root", "account_logo_root"]:
        Path(profile[key]).mkdir(parents=True, exist_ok=True)
    brand_logo = Path(profile["brand_logo_path"])
    brand_logo.parent.mkdir(parents=True, exist_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Switch fb_shorts_automation storage profile.")
    parser.add_argument("--profile", choices=["d_drive"])
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--ensure-dirs", action="store_true")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    if args.profile:
        profile = set_active_profile(args.profile)
    else:
        profile = get_storage_profile()

    if args.ensure_dirs:
        ensure_local_dirs(profile)

    result = {
        "status": "passed",
        "active_profile": profile["name"],
        "profile": profile,
        "config_active_profile": read_config().get("active_profile"),
    }
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())




