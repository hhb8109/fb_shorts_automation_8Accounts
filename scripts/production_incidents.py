#!/usr/bin/env python3
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LEDGER_PATH = ROOT / "qa_reports" / "production_incidents.jsonl"
RECIPE_PATH = ROOT / "configs" / "production_repair_recipes.json"


def read_recipes() -> dict[str, Any]:
    return json.loads(RECIPE_PATH.read_text(encoding="utf-8-sig"))


def recipe_for(error_code: str) -> dict[str, Any]:
    return dict(read_recipes().get("recipes", {}).get(error_code, {}))


def record_incident(
    *,
    error_code: str,
    stage: str,
    drama: str = "",
    account_id: str = "",
    video_id: str = "",
    severity: str = "blocking",
    symptom: str = "",
    root_cause: str = "",
    planner_provider: str = "",
    planner_model: str = "",
    repair_attempts: int = 0,
    repair_result: str = "",
    regression_test_added: bool = False,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    recipe = recipe_for(error_code)
    recurrence_count = 1
    if LEDGER_PATH.exists():
        try:
            for line in LEDGER_PATH.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    previous = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if (
                    previous.get("error_code") == error_code
                    and previous.get("stage") == stage
                    and previous.get("drama", "") == drama
                    and previous.get("account_id", "") == account_id
                    and previous.get("video_id", "") == video_id
                ):
                    recurrence_count += 1
        except OSError:
            recurrence_count = 1
    row = {
        "incident_id": f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:10].upper()}",
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "drama": drama,
        "account_id": account_id,
        "video_id": video_id,
        "stage": stage,
        "error_code": error_code,
        "severity": severity,
        "planner_provider": planner_provider,
        "planner_model": planner_model,
        "symptom": symptom,
        "root_cause": root_cause,
        "repair_recipe": error_code if recipe else "",
        "repair_attempts": int(repair_attempts),
        "repair_result": repair_result,
        "recurrence_count": recurrence_count,
        "regression_test_added": bool(regression_test_added),
        "extra": extra or {},
    }
    LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row
