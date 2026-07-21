# Formal Production Contract

Machine source of truth:

```text
D:/fb_shorts_automation_8Accounts/configs/formal_production_contract.json
```

If this document conflicts with the JSON contract, the JSON contract wins.

## Current Rule Summary

This project keeps the original 8-account production format:

- dynamic short IDs are `short_NNN`;
- new dynamic shorts are 50-60 seconds including the final black CTA;
- 04 long preview and 05 narrated highlight are on-demand only;
- requested account/video scope must be completed unless a true external blocker exists.

## Local Model Authority

- Formal production uses local-model candidate artifacts under `ai_assists/local_model/`.
- External provider routing is removed from formal story selection, visual verification, and publish-copy reconciliation.
- Candidate-stage publish copy is disabled.
- Final publish copy is generated after locked `final_edit_evidence.json` by `scripts/local_final_copy_reconcile.py`.
- Certification binds the active contract, local candidate file, local subtitle evidence, and local allocation manifest.

## Editorial Rules

- Source truth, strong opening, continuity, comprehension, cliffhanger truth, publish-copy evidence match, requested-scope completion, account differentiation, and dedupe are the priority order.
- A lack of eight fully exclusive raw Hooks does not by itself block an eight-account request.
- Mechanical scrambling or timecode sliding is forbidden when it damages story comprehension.
- A single contiguous raw source interval must not exceed 15 seconds.
- Same-account body overlap above 8 seconds is blocking.

## Dynamic Short Structure

Every short must contain:

```text
future conflict preview
-> cause/context return
-> return beyond preview point
-> final source-grounded cliffhanger
-> black CTA
```

The opening preview is a hard 3-5 second unit. If a complete dialogue/action beat cannot fit, select a different Hook.

The emotion cycle repeats every four shorts:

```text
humiliation_suspense
counterattack_eve
identity_reversal
reckoning_aftershock
```

## Opening Evidence

- The first frame must show a visually legible active conflict.
- High energy must be visible by 0.5 seconds.
- Neutral talking heads, walking, paperwork, black screens, logos, fades, slow setup, and narration-only openings are forbidden.
- Physical-action Hooks require local multi-frame evidence.
- `opening_visual_verification` must include at least three hashed frames with roles for first frame, trigger/conflict, and reaction/consequence.

## Publish Copy

Publish copy remains mandatory for formal delivery unless an explicit no-copy workflow is added in the contract.

Each block contains:

```text
video_id

## Video Description
✅Watch👉{tracking_link}
three evidence-grounded English sentences totaling 40-50 body words
the first 30 displayed words must already carry the tracking-link line plus the core gender/class conflict
raw or broken dialogue fragments must be distilled into short US social-media slang summaries

exactly 3 hashtags in this order: #[分类标签] #[剧名标签] #MoboReels

## Pinned Comment
unique emoji-anchored evidence-grounded comment with tracking link
```

- Before any publish copy is generated, the drama outline/about/title/final evidence must be checked for persona and genre. Female terms such as `heroine`, `she`, and `her` are allowed only for source-confirmed female-lead dramas; male-lead and BL dramas must use `hero`, `protagonist`, `male lead`, `he`, or `him`.
- Rigid publish-copy templates are blocking. Same-video account descriptions must use the 8-account first-sentence dimension matrix: accounts 1-2 protagonist crisis, 3-4 counterattack/reversal, 5-6 powerful protector/backer, 7-8 suspense question.
- Broken subtitle fragments or incomplete last-second quotes must be rewritten into complete emotional context; unknown or misheard names outside about.txt are blocking.
- Pinned Comment must be the three-part conversion loop: `😭🔥` pain recap, `💅👑` final-second FOMO question, and `🚨👇✨` CTA with the actual tracking link.
- Pinned Comment CTA must not claim unverified episode ranges such as `4-100`; use non-numeric wording such as `full story`.

Copy failures are repaired as copy-only failures. Passed video exports must not be recut or re-exported just to repair copy.

## Jianying

- Formal delivery must use Jianying export.
- Hook text coordinates, the `Full episode` text/arrow group, account visual packaging, B-roll overlay, and `DramaTitle` remain locked.
- The final `Full episode` group ends before the black CTA.
- Routine Jianying export recovery must not depend on Computer Use. The project exporter must use UIA state probing, bounded retries, stable error codes, popup closing, and cleanup repair.
- Computer Use is reserved for user-visible diagnosis or true external blockers, not ordinary production export clicking.
- Draft metadata and root index repair are mandatory.
- Completion requires final QA, originality QA, publish-copy QA, and successful draft cleanup.

## Repository Maintenance

- Active project root: `D:/fb_shorts_automation_8Accounts`.
- Private GitHub remote: `https://github.com/hhb8109/fb_shorts_automation_8Accounts.git`.
- Other repositories must not be modified while maintaining this project.
- Routine stability and optimization changes must be scoped, validated, committed, and pushed by the agent unless a true external blocker requires user action.
