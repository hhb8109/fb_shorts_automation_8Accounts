# KNOWN_ISSUES

## 2026-07-15 Legacy Plan Compatibility

- Plans generated before `2026-07-15-continuity-first-model-stable-copy-evidence` commonly lack `opening_retention_unit` and may contain too many segments.
- This is intentionally blocking. Do not weaken the new validators or copy old plan structures forward.
- For the next non-export test, generate a fresh Gemini candidate and Codex plan for one drama, one `video_id`, and all requested accounts; run scoped `formal_stability_gate.py` before any Jianying execution.

> Current redesign target: `2026-07-15-continuity-first-model-stable-copy-evidence`. Historical readiness notes below do not mean the current scripts already implement the new contract. Until code and regression tests are upgraded, formal production remains subject to the implementation gaps reported in the 2026-07-15 review.

## 2026-07-15 Rule Refactor Complete, Code Implementation Pending

The formal rule files have been upgraded. The current production scripts have not yet been fully refactored to implement all new requirements. Do not treat rule-file validation as production readiness.

Blocking implementation work before formal production testing:

- fix the Gemini five-industry-tag validator mismatch;
- enforce video-specific segment counts for base and variants;
- pass requested accounts and video IDs through every validator;
- replace isolated exclusive-hook gating with `opening_retention_unit` continuity validation;
- retain continuity/evidence fields through Editorial Plan, Edit Job, and Final Render Job;
- generate `final_edit_evidence.json`;
- add Gemini final-copy reconciliation after Edit Job lock;
- validate Description sentences and Pinned Comment against evidence IDs;
- update Description by account + video block without deleting unrequested blocks;
- make formal entrypoints invoke all mandatory scoped gates automatically;
- make Jianying metadata sync and root-index correctness blocking;
- add incident ledger, stable Error Codes, bounded repair recipes, and regression promotion.

Until these items are implemented and tested, do not run a new formal delivery under the assumption that the 2026-07-15 contract is enforced by code.

## Status 2026-07-11: Queue Automation And Scope-Aware Gates Active

- User-facing production control is natural language only; the agent runs internal scripts and repairs recoverable errors.
- `scripts/production_queue.py` is the broad/default production orchestrator.
- Scope-aware validation is active for Gemini candidates, Codex plan preflight, delivery plan-only, and project health check.
- Selected-video production validates only requested video ids and is formal production.
- Plan-only with nested blocking issues must fail top-level status; health checks must not pass with nested blocking issues.

## Current Production Readiness Notes

- `2.My Possessive Twins Alpha Mate` currently passes selected-scope plan-only for `04_long_conversion_preview` across 8 accounts.
- Full playlist5 production still requires valid Gemini/Codex plan coverage for all requested video ids before it can pass. This is expected blocking behavior, not a false positive.
- Gemini full 8x5 JSON is not required for selected-video production; small shards are allowed for stability.

## Encoding

Older documents may contain mojibake. Use UTF-8 encoding for all new files.

## Legacy Scripts

- `maintenance/legacy_entrypoints/final_delivery_account01.py` and `maintenance/legacy_entrypoints/final_delivery_account02_fresh.py` are archived legacy entrypoints. Use `scripts/production_queue.py` for broad/default goals and `scripts/deliver_accounts.py` as the delivery worker.

## Jianying Version

Jianying 5.9 is locked. New drafts must produce `draft_info.json`. Only `draft_content.json` means suspend delivery.

## Subtitle Cache

Re-transcribe only when source MP4 changes or `combined_story.srt/json` is missing.
