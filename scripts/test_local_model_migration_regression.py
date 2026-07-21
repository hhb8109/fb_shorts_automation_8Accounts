#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

import formal_plan_schema

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    contract = json.loads((ROOT / "configs" / "formal_production_contract.json").read_text(encoding="utf-8-sig"))
    queue_source = (ROOT / "scripts" / "production_queue.py").read_text(encoding="utf-8")
    deliver_source = (ROOT / "scripts" / "deliver_accounts.py").read_text(encoding="utf-8")
    schema_source = (ROOT / "scripts" / "formal_plan_schema.py").read_text(encoding="utf-8")
    checks = [
        {
            "name": "contract_uses_local_model_candidates",
            "ok": "local_model_candidates" in contract.get("scope", {}).get("applies_to", []),
        },
        {
            "name": "final_copy_uses_local_reconcile_script",
            "ok": "local_final_copy_reconcile.py" in queue_source and "local_final_copy_reconciliation_failed" in queue_source,
        },
        {
            "name": "delivery_gate_uses_local_candidate_root",
            "ok": "ai_assists/local_model" in deliver_source and "validate_local_candidates" in deliver_source,
        },
        {
            "name": "certification_fingerprints_local_artifacts",
            "ok": "local_model_candidate_sha256" in schema_source and "selection_input_sha256" in schema_source,
        },
        {
            "name": "fingerprint_keys_match_runtime",
            "ok": set(formal_plan_schema.current_input_fingerprints({"drama_folder_name": "__missing__"})) == {
                "formal_contract_sha256",
                "local_model_candidate_sha256",
                "selection_input_sha256",
                "allocation_manifest_sha256",
            },
        },
    ]
    failed = [item for item in checks if not item["ok"]]
    result = {"status": "passed" if not failed else "failed", "failed_cases": failed, "cases": checks}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
