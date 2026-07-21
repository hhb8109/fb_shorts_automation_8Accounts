# Fixed Delivery Flow

## 2026-07-18 nonlinear cliffhanger timeline update

- Compile dynamic shorts as flash-forward, cause flashback, return beyond the preview, and a new source-grounded cliffhanger.
- Keep each contiguous raw source clip at 15 seconds or less and block same-account body overlap above 8 seconds.
- Allow explained non-linear and cross-episode jumps inside one conflict chain with explicit bridge evidence; block random montage and incomplete boundaries.
- The 0-3 second screen Hook text remains an overlay only.
- Keep exactly one `Full episode` text+arrow group. It starts at second 3 when the Hook overlay disappears and remains through the final story frame.
- Add one full-timeline `DramaTitle` text track with calibrated red styling and CJK-aware auto-wrap.
- Do not pad final duration with transition black screens.


Version: `2026-07-19-verified-opening-unique-cta-v4`

## 2026-07-19 additional blocking checks

Before Jianying, the exact compiled job must block calm/motion-blurred openings, flash-forward previews longer than five seconds, dangling subtitle fragments, unfulfilled screen-Hook claims, emotion-invalid final beats, and generic or unsupported black CTA text. Model scores and boolean declarations alone are not evidence.

This document defines the formal production stages. The machine contract in `configs/formal_production_contract.json` wins on conflict.

## 1. User control

- The user gives natural-language goals.
- Default account scope is registry-new dramas and eight accounts. Video count/type comes from the user's natural-language request; 04 and 05 are on-demand only.
- Explicit drama/account/video scope is authoritative.
- Do not ask the user to run commands.
- Routine repair, retry, model switching, QA, cleanup, and reporting are internal responsibilities.

## 2. Formal task identity

Every task uses:

```text
drama + account_id + video_id + source_revision + plan_version
```

The task must be idempotent and resumable. Passed account/video pairs are preserved while failed pairs are repaired.

## 3. Transaction stages

```text
pending
preparing
local_candidates_ready
editorial_plan_ready
edit_job_validated
final_edit_evidence_ready
local_final_copy_ready
final_render_job_ready
draft_created
exported
final_qa_passed
cleanup_passed
registered
```

A later stage may not be marked complete when an earlier required stage failed.

## 4. Phase 0 — environment and rule preflight

Automatically validate:

- current machine contract parses;
- local-model and eight-account configs parse;
- repair recipes parse;
- active rule values are semantically consistent;
- requested accounts and video IDs are valid;
- input, output, shared assets, Python, Jianying, exporter, and ffmpeg paths exist;
- B-roll overlay is enabled with one stable silent low-opacity source per account;
- three shared Jianying effects plus one account-specific border effect are required;
- no unsafe output or registry conflict exists.

Formal stability validation requires:

```text
plan
requested accounts
requested video ids
strict mode
```

An unscoped stability pass is not a formal pass.

## 5. Phase 1 — source preparation

For each drama:

- read `about.txt`;
- extract the actual tracking link;
- determine the drama genre;
- validate source episodes;
- validate or prepare `combined_story.srt/json`;
- validate the Codex input packet;
- record the source revision.

Retranscribe only when the source changed or the required subtitle cache is missing.

## 6. Phase 2 - local-model candidate generation

Formal production uses local-model artifacts for story allocation and final evidence-grounded publish copy. External provider routing is forbidden for selection, visual verification, and publish copy.

Generate candidates for exactly the requested account/video scope. Small shards are preferred.

Candidate output includes:

- story understanding;
- high-energy segments;
- account-angle candidates;
- opening candidates;
- subtitle evidence references;
- allocation manifest entries;
- model provenance for the local model path.

Candidate-stage publish copy is disabled. Final copy is generated only from locked final-edit evidence.

If local-model JSON fails:

1. repair JSON formatting without inventing content;
2. retry the same scope once;
3. split to smaller account shards;
4. retry one account/video;
5. record an incident if retries were required.

Do not silently replace local-model candidate output with generic copy or synthetic story facts.

## 7. Phase 3 - deterministic Editorial Plan

The planner projects and repairs local-model candidates into the shared Editorial Plan schema. Models produce candidates only; deterministic gates sign readiness.

The plan must contain every requested account/video pair and no requirement for unrequested pairs.

The plan must define:

- account angle and evidence;
- allocation tier A/B/C;
- opening retention unit;
- final segment list;
- complete dialogue/action review;
- body structure;
- hook payoff;
- ending;
- screen hook;
- narration where required;
- real local-model provenance.

## 8. Phase 4 — editorial continuity gate

Validate each requested pair:

- Hook is high energy.
- Hook is a complete dialogue/action beat.
- Context bridge exists.
- Bridge explains or continues the hook.
- First 20 seconds establish the main conflict.
- No unexplained character/location/time switch.
- Body advances or pays off the hook promise.
- Segment boundaries are subtitle/action safe.
- Segment count matches the video type.
- Account angle matches evidence.
- Exact duplicate full video is absent.
- Controlled reuse is declared.

Do not block solely because eight fully exclusive raw hooks are unavailable.

On failure:

- repair the failed pair only;
- add adjacent context or replace the hook;
- never repair by mechanically scrambling unrelated segments;
- record the error code and repair result.

## 9. Phase 5 — Edit Job compilation

Compile a copy-independent Edit Job from the validated Editorial Plan.

The Edit Job is the deterministic account-specific result after:

- approved variant selection;
- segment normalization;
- narration clamping;
- account subtitle/filter/logo profile;
- screen-hook normalization;
- timeline construction;
- output naming.

The Edit Job must retain:

- opening retention unit;
- final segment order;
- account angle evidence;
- allocation tier;
- controlled reuse declaration;
- continuity assessment;
- local-model provenance.

Do not finalize publish copy yet.

## 10. Phase 6 — final edit evidence

Generate `final_edit_evidence.json` from the locked Edit Job.

For each evidence item record:

```text
evidence_id
episode_id
source_file
local_start_seconds
local_end_seconds
subtitles
verified_characters
verified_objects
verified_actions
verified_reactions
visual_evidence_source
```

Rules:

- Evidence must come from final account-specific segments.
- Candidate segments not present in the Edit Job are excluded.
- Other-account evidence is excluded.
- Subtitle facts are directly usable.
- Visual-only facts require keyframe or equivalent verification.
- About text alone cannot prove an event appears in the video.

## 11. Phase 7 - local final copy reconciliation

Send one account/video evidence package at a time to `scripts/local_final_copy_reconcile.py`.

The local final-copy reconciliation returns:

- exactly three Description sentences;
- evidence IDs for each sentence;
- evidence-grounded Pinned Comment;
- Pinned Comment evidence IDs;
- 8–12 authorized genre-matched hashtags;
- exact industry-tag tail;
- interaction copy if required.

Required industry tail:

```text
#ShortDrama #MiniSeries #BingeWatch #PlotTwist #MoboReels
```

Final copy may not use other-account evidence or unused whole-drama events.

## 12. Phase 8 — final copy evidence gate

Validate:

- Description sentence count is exactly three;
- every sentence has valid evidence IDs;
- Pinned Comment has valid evidence IDs;
- evidence belongs to the current account/video;
- every name, relationship, object, action, reaction, and outcome is supported;
- no URL exists in the Description body;
- the exact watch line is immediately below the Description heading;
- Pinned Comment contains the actual tracking link;
- hashtags match the drama genre;
- industry tags appear in the exact final order;
- final-file copy is unique across accounts.

Evidence coverage must be 100%.

Copy failure repairs copy only. Do not recut video for a copy-only failure.

Before final copy enters the render job, normalize hashtags deterministically:

- remove unauthorized and duplicate tags;
- keep no more than seven authorized story/angle tags;
- append the exact five industry tags in the required final order;
- preserve the evidence-grounded Description and Pinned Comment.

When a current Jianying export has already passed video, duration, naming, subtitle/effect, and provenance QA, and the only blockers are `publish_copy_structure_failed`, use the formal `--copy-only-repair` mode. It must verify the current `final_delivery_qa_report.json`, update Description, rerun publish-copy/final QA, clean the remaining drafts, and register completion without recutting or re-exporting video.

## 13. Phase 9 — Final Render Job

Merge the locked Edit Job and passed final copy.

Before draft creation validate:

- run `validate_pre_export_account_batch()` on the exact final render jobs for every requested account/video pair;
- construct `editorial_continuity` before returning the gate result;
- require `editorial_continuity.status: passed`;
- require `editorial_continuity.validated_account_video_count` to equal the requested pair count;
- require `editorial_continuity.issues` to be empty;
- block before Jianying on missing fields, undefined state, runtime exception, count mismatch, or continuity failure;
- write the pre-export report under the drama QA directory;
- requested scope;
- final output filename uses the original playlist number;
- final timeline;
- opening retention unit;
- final evidence reference;
- final copy reference;
- account assets;
- source files;
- subtitle cache;
- narration;
- four effects;
- B-roll overlay must cover the full timeline, use the account-matched `video_b_pool` file, remain muted, and use the uniform Jianying alpha `0.015` (1.5%).

The pre-export gate may not be bypassed or monkey-patched during production. If the formal entrypoint itself raises an exception, record an Incident, stop before Jianying, repair the code in a non-production phase, add a regression test, rerun compile/quality/stability/pre-export checks, and then retry the same scope.

## 14. Phase 10 — Description update

Update at account + video-block granularity.

Selected-video reruns replace only the selected block. Preserve:

- unrequested accounts;
- unrequested videos in the requested account;
- drama header;
- viral outline.

Never reset the whole Description implicitly. Upsert only requested account/video blocks for dynamic shorts and optional 04/05.

Each final block:

```text
video_id

## Video Description
✅Watch👉{actual_tracking_link}
three evidence-grounded English sentences

authorized hashtags

## Pinned Comment
evidence-grounded emoji-anchored comment with actual tracking link
```

## 15. Phase 11 — Jianying draft creation

Use Jianying 5.9 and the formal generic delivery flow.

Every draft requires:

- `draft_info.json`;
- `draft_meta_info.json`;
- real timeline duration;
- real `draft_cover.jpg`;
- valid `root_meta_info.json`;
- root entry pointing to `draft_info.json`;
- valid tracks/materials schema;
- dialogue subtitle track;
- account subtitle flower-text material reference;
- account filter;
- account and brand logos;
- four formal effects;
- narration and narration subtitles for video 05.

If only `draft_content.json` exists, or schema is incompatible, suspend that task and record an incident.

## 16. Phase 12 — export

Before each export:

- rerun draft metadata/root-index repair;
- quarantine stale target output;
- ensure `draft_cover.jpg` exists independently of publish-copy generation;
- verify the expected output name;
- verify the draft belongs to the current drama/account/video.
- treat exporter path errors as recoverable when the current Jianying attempt already produced a valid MP4 in a known misdirected location;
- accept a valid target MP4 when the temporary misdirected source remains locked, and record that as cleanup work rather than export failure.

Formal outputs must come from Jianying export.

Forbidden:

- FFmpeg concat repair;
- burned-in emergency subtitle repair;
- copying stale MP4s;
- `--finalize-existing`;
- treating an old output as a current export.

The exporter must poll for current output while Jianying is running. If the output is recovered or appears before the controller exits, stop waiting on the controller and continue to QA.

## 17. Phase 13 — final QA

Validate:

- every requested output exists;
- file size is valid;
- duration matches the video type;
- physical filename matches original playlist number;
- output was created by the current Jianying attempt;
- no black-screen/export issue;
- subtitles and effects exist;
- narration exists when required;
- final Description contains the requested block;
- final copy evidence coverage is 100%;
- final copy does not describe unsupported events;
- account similarity and controlled-reuse risk are reported;
- selection logic and continuity findings are reported.

## 18. Phase 14 — cleanup

After successful formal delivery:

- close or release Jianying before deleting generated drafts when the previous run left locked draft files;
- delete every Jianying draft created for the delivery;
- prune invalid root metadata;
- verify root entries no longer point to deleted drafts;
- write the cleanup report.

Completion requires:

```text
cleanup_enabled: true
failed_draft_count: 0
```

Draft-only review is the only exception.

If all requested MP4s already passed current Jianying export QA and the only remaining blocker is draft cleanup, run cleanup-only repair. Cleanup-only repair must not create new Jianying drafts, must not call the exporter, must preserve passed MP4s, must delete only the exact generated draft names, and must prune `root_meta_info.json`.

## 19. Phase 15 — registry and reporting

Register delivery only after:

- every requested account/video passed;
- final copy passed;
- final QA passed;
- cleanup passed.

Selected-video delivery is registered only for the selected video IDs and must not claim full playlist5 completion.

The user report must summarize:

- requested and delivered scope;
- planner provider/model;
- allocation tiers;
- Hook/bridge/payoff logic;
- continuity risks;
- copy evidence coverage;
- controlled reuse;
- exports;
- QA;
- incidents and repairs;
- cleanup.

## 20. Incident recording

Every blocking or retried failure writes to:

```text
qa_reports/production_incidents.jsonl
```

Required fields:

```text
incident_id
occurred_at
drama
account_id
video_id
stage
error_code
severity
planner_provider
planner_model
symptom
root_cause
repair_recipe
repair_attempts
repair_result
recurrence_count
regression_test_added
```

Use `configs/production_repair_recipes.json`.

Known errors may use bounded automatic repair. Unknown errors must be analyzed outside formal production. Production-time monkey-patching and self-modifying code are forbidden.

## 21. Error codes

Core codes include:

```text
MODEL_JSON_FAILED
PLAN_SCOPE_MISMATCH
PLAN_SEGMENT_COUNT_INVALID
ACCOUNT_ANGLE_MISMATCH
HOOK_DIALOGUE_CLIPPED
HOOK_ACTION_INCOMPLETE
HOOK_BODY_CONTINUITY_FAILED
UNEXPLAINED_TIME_OR_CHARACTER_SWITCH
HOOK_PROMISE_NOT_PAID_OFF
COPY_EVIDENCE_MISSING
COPY_VIDEO_MISMATCH
PINNED_COMMENT_DUPLICATE
HASHTAG_GENRE_MISMATCH
JY_DRAFT_SCHEMA_INVALID
JY_METADATA_SYNC_FAILED
JY_ROOT_INDEX_INVALID
JY_EXPORT_FAILED
JY_CLEANUP_FAILED
RULE_DRIFT_DETECTED
REGISTRY_CONFLICT
STALE_OUTPUT_DETECTED
```

## 22. Continuous improvement

After every production run, generate a post-production summary:

```text
requested scope
success/failure count
planner models used
model switches
repair attempts
continuity failures
copy evidence failures
Jianying failures
cleanup failures
new error codes
recurring error codes
recommended regression tests
```

Successful new repair behavior must be converted into a regression test before becoming a formal production rule.
# 2026-07-16 Hook 字幕/火焰、持续箭头组与剧名标题写入

`scripts/deliver_accounts.py` 在生成最终 timeline 时必须：

1. 强制覆盖旧 plan/外部模型坐标，将 `ScreenHookLine1` 与 `ScreenHookFire` 写为 `transform_y=-0.6710416667`。
2. 将 `ScreenHookLine2` 写为 `transform_y=-0.78125`。
3. 保持三条 Hook 轨道为 0-3 秒。
4. 历史 `post_hook` 箭头组已停用；第 3 秒 Hook 文字消失时不得切断剧情。
5. 保留唯一 `pre_ending` 箭头组，文字与贴纸从第 3 秒开始持续到正文最后一帧，并在黑底 CTA 前结束。
6. 创建全时间线 `DramaTitle` 轨道；标题按 `title → drama_name → drama_folder_name` 取值并清理开头数字编号。
7. `DramaTitle` 使用 `X=0`、`Y=0.9`、字号 6、红色 `#FE5252`、黑色描边和 5% 黑色背景；按中英文显示宽度自动换行，最多 3 行，极长标题最低字号 4.2。
8. preflight 对唯一 `pre_ending` 组的数量、分组名、资源 ID、文字和时序，以及 `DramaTitle` 的文本、换行、坐标、字号和全时间线覆盖执行阻塞校验。

# 2026-07-18 Cliffhanger Gradient Override

This section defines the current story-timeline rules without changing account Jianying packaging.

1. Hook text remains a 0-3 second visual overlay and never defines a story cut.
2. The legacy `post_hook` 3-6 second arrow group is forbidden.
3. Exactly one `pre_ending` `Full episode` text+arrow group starts at second 3 and remains through the final story frame before the black CTA.
4. Every draft contains one full-timeline `DramaTitle` track using the calibrated red style and CJK-aware wrapping.
5. Dynamic and legacy shorts use 3-8 complete information beats; coalescing may never create a contiguous source clip longer than 15 seconds.
6. Preflight permits explained flash-forward/flashback/cross-episode jumps and blocks incomplete boundaries, missing bridge evidence, same-account body overlap above 8 seconds, missing Cliffhanger evidence, invalid arrow timing, missing/overflowing DramaTitle text, and automatic inter-segment black screens.
