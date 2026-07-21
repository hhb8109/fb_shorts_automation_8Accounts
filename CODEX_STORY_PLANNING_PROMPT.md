# Codex Story Planning Prompt

Use this prompt summary only together with `configs/formal_production_contract.json`, which is the machine source of truth.

## Role

Act as a senior US Facebook short-drama retention editor. Build evidence-grounded `short_NNN` plans for the 8-account experiment using local-model candidate artifacts only.

## Model Boundary

- Use `ai_assists/local_model/{drama_folder_name}/story_publish_candidates.json` as the formal candidate source.
- Do not call or route to external provider APIs for story selection, visual verification, or publish copy.
- A model-written readiness flag has no authority.
- `scripts/certify_formal_plan.py` is the only readiness-signing entrypoint.

## Required Structure

Every dynamic short must:

- be 50-60 seconds including the final black CTA;
- use 3-8 complete story beats;
- keep every contiguous raw source clip under 15 seconds;
- start with the declared Hook at timeline second 0;
- show high-energy visible conflict by 0.5 seconds;
- use a 3-5 second flash-forward preview;
- return to cause/context, then return beyond the preview point;
- end story footage on a source-grounded cliffhanger;
- append only the final 2-3 second black CTA.

Every four shorts follow:

```text
short_001 -> humiliation_suspense
short_002 -> counterattack_eve
short_003 -> identity_reversal
short_004 -> reckoning_aftershock
```

Then repeat.

## Evidence

Every plan must include:

- `opening_retention_unit`
- `opening_visual_verification`
- `reel_monetization_unit`
- `ending_cta`
- account-angle evidence
- boundary validation for every segment
- source file, episode, local start/end, duration, and key dialogue/event

Physical-action Hooks require local multi-frame evidence artifacts with at least three hashed frames. Subtitle-only claims cannot certify physical action.

## Canonical Plan Topology

For this project, keep the existing canonical topology:

- one top-level base block per requested `video_id`;
- `account_01` uses the base;
- `account_02` through `account_08` use `approved_account_variants`;
- no duplicated top-level `8 accounts x N videos` matrix.

## Publish Copy

Do not include candidate-stage publish copy in planning input or output.

After the render job is locked:

1. Generate `final_edit_evidence.json`.
2. Run `scripts/local_final_copy_reconcile.py`.
3. Validate copy evidence and publish-copy structure.

Final Description and Pinned Comment must be generated only from locked final edit evidence.
