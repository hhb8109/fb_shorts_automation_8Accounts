#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


ROOT = Path("D:/fb_shorts_automation_8Accounts")
CONFIG_PATH = ROOT / "configs" / "storage_profiles.json"


def read_config() -> dict[str, Any]:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def write_config(data: dict[str, Any]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def active_profile_name(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    env_value = os.environ.get("FB_STORAGE_PROFILE", "").strip()
    if env_value:
        return env_value
    return str(read_config().get("active_profile", "d_drive"))


def get_storage_profile(explicit: str | None = None) -> dict[str, Any]:
    data = read_config()
    name = active_profile_name(explicit)
    profiles = data.get("profiles", {})
    if name not in profiles:
        raise SystemExit(f"Unknown storage profile: {name}. Available: {', '.join(sorted(profiles))}")
    profile = dict(profiles[name])
    brand_logo = Path(str(profile.get("brand_logo_path", "")))
    fallback_brand_logo = Path("D:/fb_shorts_shared/assets/图片logo.png")
    if profile.get("brand_logo_path") and not brand_logo.exists() and fallback_brand_logo.exists():
        profile["brand_logo_path"] = str(fallback_brand_logo).replace("\\", "/")
    profile["name"] = name
    return profile


def storage_path(key: str, explicit: str | None = None) -> Path:
    value = get_storage_profile(explicit).get(key)
    if not value:
        raise SystemExit(f"Storage profile missing key: {key}")
    return Path(str(value))


def set_active_profile(name: str) -> dict[str, Any]:
    data = read_config()
    profiles = data.get("profiles", {})
    if name not in profiles:
        raise SystemExit(f"Unknown storage profile: {name}. Available: {', '.join(sorted(profiles))}")
    data["active_profile"] = name
    write_config(data)
    profile = dict(profiles[name])
    profile["name"] = name
    return profile




