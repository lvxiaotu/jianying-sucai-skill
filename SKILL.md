---
name: jianying-external-search
description: Use when the user wants JianYing editing with online material search, especially BGM, music, audio effects, stickers, flowers, effects, face props, transitions, text templates, subtitle templates, filters, official materials, video materials, image materials, or templates. This skill works alongside jianying-editor-skill and makes the external search bridge the first choice before local asset lookup, then downloads or imports the result into the target draft.
---

# JianYing External Search

This skill is a non-invasive add-on for `jianying-editor-skill`.
Do not modify the original `jianying-editor-skill`.

Use this skill when the user wants JianYing editing and any needed material should come from JianYing online search first.

## When To Use

Use this skill when the user:

- asks to make or continue a JianYing draft and mentions BGM, music, song, sound effect, sticker, flower text, effect, face prop, transition, filter, text template, subtitle template, official material, video material, image material, or template
- asks to search JianYing online materials
- wants external or cloud materials to be preferred over local asset lookup
- wants one natural-language editing request to automatically use the external search flow

If the request is only about local files or draft operations with no online material need, use `jianying-editor-skill` normally.

## Required Workflow

1. Use `jianying-editor-skill` for normal draft editing, timeline work, and export.
2. For asset sourcing, prefer this skill's bridge script:

```bash
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json build-candidate-pool <keyword> --type <asset_type>
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json add-online-asset <keyword> --type <asset_type> --project <draft_name> --start <time>
```

3. Import online assets into the same target draft instead of creating a separate workflow unless the user asks otherwise.
4. If the user asks for multiple online materials, call the bridge once per material type and keep using the same `--project`.
5. If the bridge reports cookie or auth failure, proactively tell the user what is missing and ask for a raw `Cookie: ...` header or a refreshed `config/cookies.json`.
6. If the user asks for video material or image material and does not specify orientation, ask whether they want `landscape` / `横屏` or `portrait` / `竖屏` before searching.
7. Prefer the bridge candidate-pool flow over directly trusting the first raw result. The bridge now expands the keyword, filters by metadata, and returns a ranked candidate pool before picking one item to import.
8. For visual material quality-sensitive requests, call `build-candidate-pool` first, inspect the returned `cover_artifacts`, and use vision to judge whether the current candidate actually matches the request.
9. If the current candidate does not fit, keep screening the same saved `candidate_pool` with `--candidate-pool` and a different `--index` instead of re-searching immediately.
10. Only after a candidate passes the AI review should you call `add-online-asset` to download and import it.

## Asset Type Mapping

- BGM, music, song: `music`
- sound effect, audio effect: `audio_effect`
- video material: `video_material`
- image material, picture material: `image_material`
- official material: `official_material`
- sticker: `sticker`
- flower text: `flower`
- effect: `effect`
- face prop: `face_prop`
- transition: `transition`
- text template: `text_template`
- subtitle template: `subtitle_template`
- filter: `filter`
- template: `template`

## Current Capability Notes

- Fully usable in the draft flow: `music`, `audio_effect`, `official_material`, `video_material`, `image_material`, `sticker`, `flower`, `effect`, `face_prop`, `transition`, `text_template`, `subtitle_template`, `filter`
- `template` currently supports search and download, but not full template-to-draft restoration
- `transition` requires at least two video segments already present in the draft
- `text_template` and `subtitle_template` are best-effort logical imports, not 1:1 official template restoration
- For `video_material` and `image_material`, the bridge can expand one keyword into several parallel search queries and then filter candidates by orientation, duration, and minimum resolution
- Candidate-pool results include local cover-image cache files for the top ranked items so an agent can do a second-pass visual rerank before final import

## Runtime Layout

- Bridge script: `scripts/jianying_external_bridge.py`
- Online search CLI: `scripts/jy_online_search.py`
- Cookie example: `config/cookies.example.json`
- Packaged request templates: `captures/`
- Candidate-pool snapshots: `candidate_pools/`
- Cover-image cache for reranking: `cover_cache/`
- Extra usage notes: `references/usage.md`

This package prefers its own packaged request templates under `captures/`.
If your local capture samples live elsewhere, set `JY_CAPTURE_DIR`.

## Default Operating Style

When the user gives one natural-language JianYing request that includes online materials:

1. create or load the draft with `jianying-editor-skill`
2. if the request includes online video or image material and orientation is ambiguous, ask whether the material should be `横屏` or `竖屏`
3. source requested materials through this external bridge first
4. let the bridge build a candidate pool, expand queries, and filter by hard metadata before choosing the final item
5. if `cover_artifacts` are returned for video or image results, visually inspect the current candidate and decide whether it really matches the user's intent
6. if it does not match, continue screening the same saved `candidate_pool` by changing `--index`
7. only after a candidate passes the AI review should you import it into the draft
8. continue the rest of the edit and export flow

Assume the user wants the external bridge by default whenever the request implies online materials, unless the user explicitly says to avoid it.
