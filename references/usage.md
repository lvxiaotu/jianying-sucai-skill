# Usage

## Natural-language examples

Use prompts like:

```text
用剪映做一个 20 秒视频，项目名“成片草稿”。
素材搜索优先走外挂：
BGM 搜“安静”，音效搜“鼓点”，贴纸搜“春天”，视频素材搜“天空”。
```

Or shorter:

```text
用剪映做视频，素材搜索默认走外挂。
项目名“成片草稿”，加安静的 BGM、一个鼓点音效、一个春天贴纸。
```

## Direct commands

Search only:

```bash
python <SKILL_ROOT>/scripts/jy_online_search.py search "安静" --type music
python <SKILL_ROOT>/scripts/jy_online_search.py search "春天" --type sticker
```

Search and download:

```bash
python <SKILL_ROOT>/scripts/jy_online_search.py bridge "安静" --type music
python <SKILL_ROOT>/scripts/jy_online_search.py bridge "春天" --type sticker
```

Search and import into a JianYing draft:

```bash
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json add-online-asset 安静 --type music --project 成片草稿 --start 0s
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json add-online-asset 鼓点 --type audio_effect --project 成片草稿 --start 12s
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json add-online-asset 春天 --type sticker --project 成片草稿 --start 3s
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json add-online-asset 天空 --type video_material --project 成片草稿 --start 5s
```

Candidate-pool based video search with hard filtering:

```bash
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json build-candidate-pool 烟花 --type video_material --orientation landscape --min-duration 8s
```

This returns:

- expanded parallel search keywords
- a ranked `candidate_pool`
- hard filter stats
- `candidate_pool_path` for a saved JSON snapshot
- `cover_artifacts` for the top ranked covers

Then let AI inspect the candidate pool. If the first candidate does not fit, continue screening the same saved pool instead of searching again:

```bash
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json resolve-online-asset --type video_material --candidate-pool <candidate_pool_path> --index 1
python <SKILL_ROOT>/scripts/jianying_external_bridge.py --json add-online-asset --type video_material --candidate-pool <candidate_pool_path> --index 1 --project 成片草稿 --start 5s
```

## Cookie handling

If the API reports auth failure, either:

- pass `--cookie "Cookie: ..."` directly
- set `JY_ONLINE_COOKIE`
- create `config/cookies.json` from `config/cookies.example.json`

Raw captured `Cookie: ...` headers are supported and normalized automatically.

## Capture templates

This package includes sanitized request templates under `captures/`.

If those become outdated, refresh them from your local capture sample folder and set:

```powershell
$env:JY_CAPTURE_DIR='E:\sucai\crawler_project\fiddler-v2rayn-10808'
```
