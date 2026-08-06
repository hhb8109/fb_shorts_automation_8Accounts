# AGENTS - 8 Account Experiment Project

Project root: `D:/fb_shorts_automation_8Accounts`

## Authority

1. The only machine source of production rules is `configs/formal_production_contract.json`.
2. `START_HERE.md`, `FORMAL_PRODUCTION_CONTRACT.md`, and `CODEX_STORY_PLANNING_PROMPT.md` are human-facing summaries only.
3. Historical plans, old render jobs, old QA reports, old Description files, rollback snapshots, and files under `maintenance/legacy_rules_quarantine/` are evidence only. They are not production rules or prompt templates.
4. Superseded model-routing scripts, provider configs, and external-model fallback paths must not be used by formal production.

## Local Model Boundary

1. Formal story selection, plan compilation, validation, and publish-copy reconciliation use the local model path.
2. External provider routing is removed from formal production. Do not use cloud model modes, provider-switch scripts, or third-party API fallbacks for selection, visual verification, or publish copy.
3. Local candidates live under `ai_assists/local_model/{drama_folder_name}/`.
4. The formal candidate file is `story_publish_candidates.json`; certification binds it together with `subtitle_evidence.jsonl`, `allocation_manifest.json`, and the active contract.
5. Candidate-stage publish copy remains disabled. Final publish copy is generated only after locked `final_edit_evidence.json` exists.

## Formal Production Format

1. This project keeps its existing 8-account format and must not inherit Beidou's `reel_NNN` or 30-40 second duration.
2. New short videos use `short_NNN`.
3. Dynamic shorts must be 50-60 seconds including the final black CTA.
4. Every four shorts cycle through `humiliation_suspense`, `counterattack_eve`, `identity_reversal`, and `reckoning_aftershock`.
5. Every short uses the current flash-forward, cause flashback, return-beyond-preview, and source-grounded cliffhanger structure.
6. Each short uses 3-8 complete story beats. A single contiguous raw source clip must not exceed 15 seconds.
7. Same-account body source overlap above 8 seconds is blocking.
8. Long and narrated formats are on-demand only and are never added implicitly.

## Evidence And Gates

1. Models produce candidates only. `scripts/certify_formal_plan.py` is the only readiness-signing entrypoint.
2. The first timeline frame must already show a visually legible active conflict. Neutral setup, black screens, logos, slow establishing shots, and narration-only openings are forbidden.
3. Physical-action Hooks require local multi-frame evidence artifacts. Subtitle-only claims cannot certify a slap, push, fall, grab, kick, kneel, document tear, or similar action.
4. `opening_visual_verification` must contain at least three hashed evidence frames with roles covering first frame, trigger/conflict, and reaction/consequence.
5. Boundary booleans are never trusted alone. Gates recheck exact subtitle ranges, sentence/action boundaries, continuity, CTA evidence binding, account coverage, and source overlap.
6. Before any Jianying draft/export, `validate_pre_export_account_batch()` must validate the exact compiled render jobs for the requested account/video matrix.

## Token-Light Formal Workflow

1. Default first read for production orientation is `scripts/formal_read_state.py`; do not open full candidate, QA, render-job, or subtitle-evidence files unless the compact state or a slice tool cannot answer the specific question.
2. Use `scripts/formal_read_slice.py` for single candidate, subtitle evidence, final-edit evidence, and render-job slices.
3. Use `scripts/formal_read_qa_failures.py` for failed-only QA summaries instead of reading full QA reports.
4. Use `scripts/formal_hook_index.py` to persist and read compact hook candidates after global discovery.
5. Hook discovery is the exception to local slicing: initial hook selection must keep global source visibility over subtitles, story context, action candidates, and visual evidence. Do not select hooks from local slices only.
6. Token savings must not weaken hook gates: first-frame conflict, physical-action multi-frame evidence, return-beyond-preview, source-grounded cliffhanger, and same-account overlap checks remain blocking.
7. Repair scope defaults to one `video_id` plus one `account_id`; cross-scope repairs require a deterministic gate to report a cross-scope issue.

## Publish Copy

1. Publish copy is retained.
2. Final copy is generated or repaired by `scripts/local_final_copy_reconcile.py` from locked `final_edit_evidence.json` only.
3. Description format remains:
   - `video_id`
   - `## Video Description`
   - exact `✅Watch👉{tracking_link}` line
   - exactly 3 evidence-grounded English sentences totaling 40-50 body words
   - the first 30 displayed words must already deliver the tracking-link line plus the core gender/class conflict; AI-style context padding is forbidden
   - raw or broken dialogue fragments such as "Last week, down the stairs" must be distilled into short US social-media slang summaries
   - exactly 3 hashtags in this order: `#[分类标签] #[剧名标签] #MoboReels`
   - `## Pinned Comment`
   - unique emoji-anchored evidence-grounded pinned comment with the actual tracking link
4. Description and pinned-comment claims require 100% final evidence coverage.
5. Before generating copy, inspect the step-1 drama outline/about/title/final evidence for gender and persona. Female terms such as `heroine`, `she`, and `her` are allowed only for source-confirmed female-lead dramas; male-lead and BL dramas must use `hero`, `protagonist`, `male lead`, `he`, or `him`.
6. Rigid publish-copy templates are forbidden. Same-video account descriptions must use the 8-account first-sentence dimension matrix: accounts 1-2 protagonist crisis, 3-4 counterattack/reversal, 5-6 powerful protector/backer, 7-8 suspense question.
7. Broken subtitle fragments or incomplete last-second quotes must be rewritten into complete emotional context; unknown or misheard character names outside the about.txt character set are blocking.
8. Pinned Comment must be the three-part conversion loop: `😭🔥` pain recap, `💅👑` final-second FOMO question, and `🚨👇✨` CTA with the actual tracking link. The CTA must not claim unverified episode ranges such as `4-100`; use non-numeric wording such as `full story`.
9. Copy-only failures must repair copy only; do not recut or re-export videos when current Jianying export QA already passed.

## Jianying

1. Formal outputs must come from Jianying export.
2. New drafts keep the existing calibrated Hook text, fire, `Full episode` arrow/text group, account border/effects, B-roll overlay, and full-timeline `DramaTitle`.
3. Hook text uses the locked coordinates: yellow line and fire `transform_y=-0.6710416667`; white line `transform_y=-0.78125`.
4. `Full episode` starts at second 3 and ends on the final story frame before the black CTA.
5. `DramaTitle` uses the locked red title style from the contract.
6. Export recovery follows the Beidou-aligned rule: recover valid current MP4s from known misdirected locations, stop waiting when live recovery succeeds, and treat locked temporary source cleanup after a valid target MP4 as cleanup work rather than export failure.
7. Routine Jianying export recovery must not depend on Computer Use. Use project exporter recovery, UIA state probing, stable error codes, bounded retries, popup closing, and cleanup repair first.
8. Computer Use is allowed only for user-visible diagnosis or a true external blocker such as a missing/uncontrollable Jianying window, not as the normal way to click through production exports.
9. If all requested MP4s passed current QA and only draft cleanup failed, run cleanup-only repair. Do not create new drafts or re-export passed videos.
10. Successful completion requires final QA, originality QA, publish-copy QA, and Jianying draft cleanup with zero failed draft deletions.

## Natural-Language Operation

The user gives delivery goals in natural language. The agent performs queueing, validation, bounded repair, retry, QA, and reporting internally. Ask the user only for true external blockers.

## Repository Maintenance

1. Maintain only `D:/fb_shorts_automation_8Accounts` for this project. Do not modify sibling or source repositories.
2. The configured private remote is `https://github.com/hhb8109/fb_shorts_automation_8Accounts.git`.
3. Routine stability and optimization work is agent-owned: inspect scope, read relevant rules, make focused edits, run targeted validation, review git status, commit, and push.
4. Ask the user only for true external blockers: expired GitHub authentication, missing source media or account assets, Jianying login requirements, unavailable local-model runtime, or ambiguous/conflicting delivery scope.
