#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from storage_profile import storage_path

ROOT = Path("D:/fb_shorts_automation_8Accounts")


def inbox_root() -> Path:
    return storage_path("inbox_root")


def default_registry_path() -> Path:
    return storage_path("delivery_registry_path")


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": "2026-06-18", "dramas": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def extract_tracking_link(text: str) -> str:
    match = re.search(r"https?://\S+", text)
    return match.group(0).strip() if match else ""


def file_fingerprint(path: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "name": path.name,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def drama_fingerprint(drama_dir: Path) -> dict[str, Any]:
    about = drama_dir / "about.txt"
    about_text = about.read_text(encoding="utf-8-sig", errors="replace") if about.exists() else ""
    mp4s = sorted(drama_dir.glob("*.mp4"), key=lambda item: item.name.lower())
    images = sorted(
        [p for p in drama_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}],
        key=lambda item: item.name.lower(),
    ) if drama_dir.exists() else []
    payload = {
        "drama_folder_name": drama_dir.name,
        "inbox_path": str(drama_dir).replace("\\", "/"),
        "tracking_link": extract_tracking_link(about_text),
        "about_txt_exists": about.exists(),
        "about_txt_size": about.stat().st_size if about.exists() else 0,
        "about_txt_mtime_ns": about.stat().st_mtime_ns if about.exists() else 0,
        "mp4_count": len(mp4s),
        "mp4_files": [file_fingerprint(path) for path in mp4s],
        "image_files": [file_fingerprint(path) for path in images],
    }
    stable = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    payload["fingerprint"] = hashlib.sha256(stable.encode("utf-8")).hexdigest()
    return payload


def scan_inbox(registry_path: Path | None = None) -> dict[str, Any]:
    registry_path = registry_path or default_registry_path()
    registry = read_json(registry_path)
    dramas = registry.setdefault("dramas", {})
    new_dramas: list[dict[str, Any]] = []
    changed_dramas: list[dict[str, Any]] = []
    completed_dramas: list[dict[str, Any]] = []
    root = inbox_root()
    for drama_dir in sorted([p for p in root.iterdir() if p.is_dir()], key=lambda item: item.name.lower()):
        current = drama_fingerprint(drama_dir)
        existing = dramas.get(drama_dir.name)
        if not existing:
            new_dramas.append(current)
        elif existing.get("fingerprint") != current.get("fingerprint"):
            changed_dramas.append({"current": current, "registered": existing})
        else:
            completed_dramas.append(current)
    return {
        "status": "passed",
        "registry_path": str(registry_path).replace("\\", "/"),
        "new_dramas": new_dramas,
        "changed_dramas": changed_dramas,
        "completed_dramas": completed_dramas,
    }


def new_drama_names(registry_path: Path | None = None) -> list[str]:
    return [item["drama_folder_name"] for item in scan_inbox(registry_path)["new_dramas"]]


def register_delivery(
    drama_folder_name: str,
    account_ids: list[str],
    output_video_count: int,
    status: str,
    delivered_video_ids: list[str] | None = None,
    delivery_scope: str = "dynamic_requested_scope",
    registry_path: Path | None = None,
) -> dict[str, Any]:
    registry_path = registry_path or default_registry_path()
    drama_dir = inbox_root() / drama_folder_name
    fingerprint = drama_fingerprint(drama_dir)
    registry = read_json(registry_path)
    registry.setdefault("dramas", {})
    previous = registry["dramas"].get(drama_folder_name, {})
    previous_ids = previous.get("delivered_video_ids", []) if isinstance(previous, dict) else []
    merged_video_ids = list(
        dict.fromkeys(
            [
                *[str(item) for item in previous_ids if str(item).strip()],
                *[str(item) for item in (delivered_video_ids or []) if str(item).strip()],
            ]
        )
    )
    record = {
        **fingerprint,
        "delivery_status": status,
        "delivered_account_ids": account_ids,
        "delivered_account_count": len(account_ids),
        "output_video_count": output_video_count,
        "delivered_video_ids": merged_video_ids,
        "last_delivery_video_ids": delivered_video_ids or [],
        "delivery_scope": delivery_scope,
        "registered_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    registry["dramas"][drama_folder_name] = record
    write_json(registry_path, registry)
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan inbox and maintain delivered-drama registry.")
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--register")
    parser.add_argument("--accounts", default="")
    parser.add_argument("--output-video-count", type=int, default=0)
    parser.add_argument("--status", default="passed")
    parser.add_argument("--json-out")
    args = parser.parse_args()

    if args.register:
        accounts = [item.strip() for item in args.accounts.split(",") if item.strip()]
        result = register_delivery(args.register, accounts, args.output_video_count, args.status)
    else:
        result = scan_inbox()
    if args.json_out:
        write_json(Path(args.json_out), result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())




