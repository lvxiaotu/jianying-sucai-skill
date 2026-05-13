import argparse
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


SEARCH_TYPE_ALIASES = {
    "video_material": "official_material",
    "image_material": "official_material",
}

BRIDGE_TYPE_CHOICES = [
    "music",
    "audio_effect",
    "official_material",
    "video_material",
    "image_material",
    "sticker",
    "flower",
    "effect",
    "face_prop",
    "transition",
    "text_template",
    "subtitle_template",
    "filter",
    "template",
]

ASSET_TRACK_DEFAULTS = {
    "music": "BGM",
    "audio_effect": "AudioTrack",
    "official_material": "VideoTrack",
    "video_material": "VideoTrack",
    "image_material": "VideoTrack",
    "sticker": "StickerOverlay",
    "flower": "FlowerText",
    "effect": "EffectTrack",
    "face_prop": "EffectTrack",
    "transition": "VideoTrack",
    "text_template": "TemplateText",
    "subtitle_template": "SubtitleText",
    "filter": "FilterTrack",
}

LOGICAL_IMPORT_TYPES = {
    "sticker",
    "flower",
    "effect",
    "face_prop",
    "transition",
    "text_template",
    "subtitle_template",
    "filter",
}

DEFAULT_OVERLAY_DURATION = "3s"

AUDIO_SUFFIXES = {
    ".mp3",
    ".wav",
    ".aac",
    ".flac",
    ".m4a",
    ".ogg",
}

VIDEO_SUFFIXES = {
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".m4v",
    ".webm",
    ".mpeg",
    ".mpg",
}

IMAGE_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".gif",
}

ARCHIVE_SUFFIXES = {
    ".zip",
    ".rar",
    ".7z",
    ".tar",
    ".gz",
    ".bz2",
}


def _configure_stdio() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _add_sys_path(path: Path, front: bool = False) -> None:
    text = str(path)
    if text in sys.path:
        return
    if front:
        sys.path.insert(0, text)
    else:
        sys.path.append(text)


def _find_jianying_skill_root() -> Path:
    current_dir = Path(__file__).resolve().parent
    env_root = os.getenv("JY_SKILL_ROOT", "").strip()
    candidates = [
        Path(env_root) if env_root else None,
        current_dir / ".agent" / "skills" / "jianying-editor",
        current_dir / ".trae" / "skills" / "jianying-editor",
        current_dir / ".claude" / "skills" / "jianying-editor",
        current_dir / "skills" / "jianying-editor",
        Path.cwd() / ".agent" / "skills" / "jianying-editor",
        Path.cwd() / ".trae" / "skills" / "jianying-editor",
        Path.cwd() / ".claude" / "skills" / "jianying-editor",
        Path.home() / ".codex" / "skills" / "jianying-editor-skill",
        current_dir.parent,
    ]
    attempted = []
    for candidate in candidates:
        if not candidate:
            continue
        candidate = candidate.resolve()
        attempted.append(str(candidate))
        if (candidate / "scripts" / "jy_wrapper.py").exists():
            return candidate
    raise ImportError(
        "Could not find jianying-editor skill root.\nTried:\n- " + "\n- ".join(attempted)
    )


def _find_online_skill_root() -> Path:
    current_dir = Path(__file__).resolve().parent
    env_root = os.getenv("JY_ONLINE_SKILL_ROOT", "").strip()
    candidates = [
        Path(env_root) if env_root else None,
        current_dir.parent,
        current_dir / "jianying-online-search-skill",
        Path.cwd() / "jianying-online-search-skill",
    ]
    attempted = []
    for candidate in candidates:
        if not candidate:
            continue
        candidate = candidate.resolve()
        attempted.append(str(candidate))
        if (candidate / "scripts" / "jy_online_search.py").exists():
            return candidate
    raise ImportError(
        "Could not find jianying-online-search-skill root.\nTried:\n- "
        + "\n- ".join(attempted)
    )


def _load_jianying_project_class():
    skill_root = _find_jianying_skill_root()
    os.environ.setdefault("JY_SKILL_ROOT", str(skill_root))
    _add_sys_path(skill_root / "scripts", front=True)
    from jy_wrapper import JyProject  # type: ignore

    return JyProject, skill_root


def _load_online_modules():
    online_root = _find_online_skill_root()
    _add_sys_path(online_root / "scripts", front=False)

    from jy_online_client import JyOnlineClient  # type: ignore
    from jy_online_config import COOKIE_EXAMPLE_PATH, load_cookie_config  # type: ignore
    from jy_online_errors import (  # type: ignore
        ApiResponseError,
        CookieRequiredError,
        JyOnlineError,
    )
    from jy_online_search import _resolve_bridge_index  # type: ignore

    return {
        "root": online_root,
        "client_cls": JyOnlineClient,
        "load_cookie_config": load_cookie_config,
        "resolve_bridge_index": _resolve_bridge_index,
        "errors": {
            "base": JyOnlineError,
            "cookie": CookieRequiredError,
            "api": ApiResponseError,
        },
        "cookie_example_path": COOKIE_EXAMPLE_PATH,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Bridge JianYing online search results into a local JianYing draft."
    )
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")

    subparsers = parser.add_subparsers(dest="command")

    resolve_parser = subparsers.add_parser(
        "resolve-online-asset",
        help="Search and download an online asset to a local file",
    )
    _add_asset_args(resolve_parser)
    resolve_parser.add_argument("--output-dir", default="", help="Override download directory")

    add_parser = subparsers.add_parser(
        "add-online-asset",
        help="Search, download, and import an online asset into a JianYing project",
    )
    _add_asset_args(add_parser)
    add_parser.add_argument("--project", required=True, help="JianYing draft name")
    add_parser.add_argument("--drafts-root", default="", help="Optional JianYing drafts root")
    add_parser.add_argument("--width", type=int, default=1920, help="Draft width")
    add_parser.add_argument("--height", type=int, default=1080, help="Draft height")
    add_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Recreate the draft instead of loading the existing project",
    )
    add_parser.add_argument("--start", default=None, help='Timeline start, for example "0s"')
    add_parser.add_argument("--duration", default=None, help='Clip duration, for example "3s"')
    add_parser.add_argument("--track", default="", help="Optional target track name")
    add_parser.add_argument("--output-dir", default="", help="Override download directory")

    return parser


def _add_asset_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("keyword", nargs="?", help="Search keyword")
    parser.add_argument("--keyword", dest="keyword_flag", default="", help="Search keyword")
    parser.add_argument(
        "--type",
        required=True,
        choices=BRIDGE_TYPE_CHOICES,
        help="Asset type",
    )
    parser.add_argument("--index", type=int, default=0, help="Requested result index")
    parser.add_argument("--count", type=int, default=10, help="Search result count")
    parser.add_argument("--cookie", default="", help="Inline JianYing Cookie header")
    parser.add_argument("--cookie-config", default="", help="Path to cookies.json")


def _resolve_keyword(args: argparse.Namespace) -> str:
    keyword = (getattr(args, "keyword_flag", "") or getattr(args, "keyword", "") or "").strip()
    if not keyword:
        raise ValueError("Missing keyword. Pass it as a positional arg or with --keyword.")
    return keyword


def _resolve_search_type(asset_type: str) -> str:
    return SEARCH_TYPE_ALIASES.get(asset_type, asset_type)


def _preferred_media_kind_for_type(asset_type: str) -> str:
    if asset_type == "video_material":
        return "video"
    if asset_type == "image_material":
        return "image"
    if asset_type in {"music", "audio_effect"}:
        return "audio"
    return "any"


def _item_matches_media_kind(item: Dict[str, Any], preferred_kind: str) -> bool:
    if preferred_kind == "any":
        return True
    if preferred_kind == "audio":
        return bool(item.get("audio_effect")) or bool(item.get("preview_url"))
    if preferred_kind == "video":
        return bool(item.get("video")) or bool(item.get("video_url"))
    if preferred_kind == "image":
        return bool(item.get("image")) or bool(item.get("item_urls")) or bool((item.get("common_attr") or {}).get("item_urls"))
    return False


def _resolve_selected_index(
    payload: Dict[str, Any],
    keyword: str,
    requested_index: int,
    requested_type: str,
    resolver,
) -> int:
    items = payload.get("items") or []
    if not items:
        return requested_index
    if requested_index != 0:
        return requested_index

    preferred_kind = _preferred_media_kind_for_type(requested_type)
    if preferred_kind == "any":
        return resolver(payload, keyword, requested_index)

    matched_indexes = [
        index for index, item in enumerate(items) if _item_matches_media_kind(item, preferred_kind)
    ]
    if not matched_indexes:
        return resolver(payload, keyword, requested_index)

    matched_payload = {"items": [items[index] for index in matched_indexes]}
    resolved_local_index = resolver(matched_payload, keyword, 0)
    return matched_indexes[resolved_local_index]


def _detect_local_media_kind(media_path: Path) -> str:
    suffix = media_path.suffix.lower()
    if suffix in AUDIO_SUFFIXES:
        return "audio"
    if suffix in VIDEO_SUFFIXES:
        return "video"
    if suffix in IMAGE_SUFFIXES:
        return "image"
    if suffix in ARCHIVE_SUFFIXES:
        return "archive"
    return "unknown"


def _safe_json_loads(value: Any) -> Dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str):
        return {}
    text = value.strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _safe_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _is_logical_import_type(asset_type: str) -> bool:
    return asset_type in LOGICAL_IMPORT_TYPES


def _extract_primary_resource_id(item: Dict[str, Any]) -> str:
    common_attr = item.get("common_attr") or {}
    return str(
        common_attr.get("resource_id")
        or common_attr.get("id")
        or item.get("resource_id")
        or item.get("id")
        or ""
    )


def _extract_primary_effect_id(item: Dict[str, Any]) -> str:
    common_attr = item.get("common_attr") or {}
    return str(
        common_attr.get("effect_id")
        or item.get("effect_id")
        or common_attr.get("id")
        or item.get("id")
        or ""
    )


def _extract_selected_texts(item: Dict[str, Any]) -> List[str]:
    text_template = item.get("text_template") or {}
    subtitle_template = item.get("subtitle_template") or {}
    sdk_extra = _safe_json_loads((item.get("common_attr") or {}).get("sdk_extra"))

    for candidate in (
        text_template.get("texts"),
        subtitle_template.get("texts"),
        sdk_extra.get("texts"),
    ):
        if isinstance(candidate, list):
            return [str(text).strip() for text in candidate if str(text).strip()]
    return []


def _extract_depend_resources(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    text_template = item.get("text_template") or {}
    subtitle_template = item.get("subtitle_template") or {}
    sdk_extra = _safe_json_loads((item.get("common_attr") or {}).get("sdk_extra"))

    for candidate in (
        text_template.get("depend_resource_list"),
        subtitle_template.get("depend_resource_list"),
        sdk_extra.get("depend_resource_list"),
    ):
        if isinstance(candidate, list):
            return [dep for dep in candidate if isinstance(dep, dict)]
    return []


def _extract_effect_adjust_params(item: Dict[str, Any]) -> List[Dict[str, Any]]:
    sdk_extra = _safe_json_loads((item.get("common_attr") or {}).get("sdk_extra"))
    setting = sdk_extra.get("setting") if isinstance(sdk_extra.get("setting"), dict) else {}
    params = setting.get("effect_adjust_params")
    if not isinstance(params, list):
        return []
    return [param for param in params if isinstance(param, dict)]


def _extract_transition_meta(item: Dict[str, Any]) -> Dict[str, Any]:
    sdk_extra = _safe_json_loads((item.get("common_attr") or {}).get("sdk_extra"))
    transition = sdk_extra.get("transition")
    return transition if isinstance(transition, dict) else {}


def _extract_special_effect_duration_ms(item: Dict[str, Any]) -> int:
    special_effect = item.get("special_effect") or {}
    if isinstance(special_effect, dict):
        value = special_effect.get("effect_duration")
        if isinstance(value, (int, float)) and value > 0:
            return int(value)

    extra = _safe_json_loads((item.get("common_attr") or {}).get("extra"))
    value = extra.get("effect_duration")
    if isinstance(value, (int, float)) and value > 0:
        return int(value)

    biz_extra = _safe_json_loads((item.get("common_attr") or {}).get("biz_extra"))
    value = biz_extra.get("effect_duration")
    if isinstance(value, (int, float)) and value > 0:
        return int(value)

    return 0


def _emit_result(payload: Dict[str, Any], as_json: bool) -> None:
    cleaned_payload = payload
    if as_json:
        print(json.dumps(cleaned_payload, ensure_ascii=False, indent=2))
        return

    data = cleaned_payload.get("data") or {}
    print(f"OK|{str(cleaned_payload.get('ok', False)).lower()}")
    print(f"CODE|{cleaned_payload.get('code', '')}")
    if cleaned_payload.get("reason"):
        print(f"REASON|{cleaned_payload['reason']}")
    if data.get("keyword"):
        print(f"KEYWORD|{data['keyword']}")
    if data.get("asset_type"):
        print(f"ASSET_TYPE|{data['asset_type']}")
    if data.get("search_type"):
        print(f"SEARCH_TYPE|{data['search_type']}")
    if data.get("selected_index") is not None:
        print(f"SELECTED_INDEX|{data['selected_index']}")
    if data.get("selected_title"):
        print(f"SELECTED_TITLE|{data['selected_title']}")
    if data.get("media_kind"):
        print(f"MEDIA_KIND|{data['media_kind']}")
    if data.get("downloaded_path"):
        print(f"RESULT_PATH|{data['downloaded_path']}")
    if data.get("project_name"):
        print(f"PROJECT_NAME|{data['project_name']}")
    if data.get("draft_path"):
        print(f"DRAFT_PATH|{data['draft_path']}")
    if data.get("imported") is not None:
        print(f"IMPORTED|{str(data['imported']).lower()}")
    if data.get("message"):
        print(f"MESSAGE|{data['message']}")
    if data.get("download_error"):
        print(f"DOWNLOAD_ERROR|{data['download_error']}")


def _ok(code: str, data: Optional[Dict[str, Any]] = None, reason: str = "") -> Dict[str, Any]:
    return {
        "ok": True,
        "code": code,
        "reason": reason,
        "data": data or {},
    }


def _fail(code: str, reason: str, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "ok": False,
        "code": code,
        "reason": reason,
        "data": data or {},
    }


def _search_and_download(args: argparse.Namespace) -> Dict[str, Any]:
    online = _load_online_modules()
    keyword = _resolve_keyword(args)
    requested_type = args.type
    search_type = _resolve_search_type(requested_type)
    cookie_config = online["load_cookie_config"](args.cookie, args.cookie_config)
    client = online["client_cls"](cookie_config=cookie_config)

    payload = client.search(keyword, search_type, count=args.count, offset=0)
    selected_index = _resolve_selected_index(
        payload,
        keyword,
        args.index,
        requested_type,
        online["resolve_bridge_index"],
    )
    selected_item = (payload.get("items") or [])[selected_index]
    selected_title = (
        selected_item.get("title")
        or (selected_item.get("common_attr") or {}).get("title")
        or selected_item.get("name")
        or ""
    )
    download_error = ""
    saved_path = None
    try:
        saved_path = client.download_from_manifest(
            payload,
            index=selected_index,
            output_dir=args.output_dir,
        )
    except Exception as exc:  # noqa: BLE001
        if not _is_logical_import_type(requested_type):
            raise
        download_error = str(exc)

    common_attr = selected_item.get("common_attr") or {}
    downloaded_path = str(Path(saved_path).resolve()) if saved_path else ""
    downloaded_media_kind = _detect_local_media_kind(Path(downloaded_path)) if downloaded_path else ""

    return {
        "keyword": keyword,
        "asset_type": requested_type,
        "search_type": search_type,
        "selected_index": selected_index,
        "selected_title": selected_title,
        "downloaded_path": downloaded_path,
        "media_kind": downloaded_media_kind,
        "download_error": download_error,
        "resource_id": _extract_primary_resource_id(selected_item),
        "effect_id": _extract_primary_effect_id(selected_item),
        "item_id": str(common_attr.get("id") or selected_item.get("id") or ""),
        "selected_item": selected_item,
        "depend_resource_list": _extract_depend_resources(selected_item),
        "template_texts": _extract_selected_texts(selected_item),
        "effect_adjust_params": _extract_effect_adjust_params(selected_item),
        "transition_meta": _extract_transition_meta(selected_item),
        "effect_duration_ms": _extract_special_effect_duration_ms(selected_item),
    }


def _load_draft_modules():
    _project_cls, skill_root = _load_jianying_project_class()
    _add_sys_path(skill_root / "scripts", front=True)
    import pyJianYingDraft as draft  # type: ignore
    from pyJianYingDraft.metadata import EffectMeta, EffectParamInstance  # type: ignore
    from pyJianYingDraft.metadata.effect_meta import EffectParam  # type: ignore

    return draft, EffectMeta, EffectParam, EffectParamInstance


def _normalize_duration(project, duration: Optional[str], fallback: Optional[str] = None) -> int:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    candidate = duration or fallback or DEFAULT_OVERLAY_DURATION
    if candidate is None:
        candidate = DEFAULT_OVERLAY_DURATION
    return draft.tim(candidate)


def _ensure_track(project, draft, track_type, track_name: str) -> None:
    ensure = getattr(project, "_ensure_track", None)
    if callable(ensure):
        ensure(track_type, track_name)
        return
    if track_name and track_name not in project.script.tracks:
        project.script.add_track(track_type, track_name)


def _find_first_track_name(project, accepted_type_name: str) -> str:
    for name, track in project.script.tracks.items():
        track_type_name = getattr(getattr(track, "track_type", None), "name", "")
        if track_type_name == accepted_type_name:
            return name
    return ""


def _find_first_video_track_name(project) -> str:
    return _find_first_track_name(project, "video")


def _find_last_video_segment(project):
    segments = _collect_video_track_segments(project)
    if not segments:
        return None, ""
    track_name, segment, _is_imported = segments[-1]
    return segment, track_name


def _collect_video_track_segments(project) -> List[Tuple[str, Any, bool]]:
    segments: List[Tuple[str, Any, bool]] = []
    for track in getattr(project.script, "imported_tracks", []) or []:
        track_type_name = getattr(getattr(track, "track_type", None), "name", "")
        if track_type_name != "video":
            continue
        for segment in getattr(track, "segments", []) or []:
            segments.append((track.name, segment, True))
    for track in project.script.tracks.values():
        track_type_name = getattr(getattr(track, "track_type", None), "name", "")
        if track_type_name != "video":
            continue
        for segment in getattr(track, "segments", []) or []:
            segments.append((track.name, segment, False))
    segments.sort(key=lambda item: item[1].target_timerange.start)
    return segments


def _append_segment_extra_material_ref(segment: Any, material_id: str, is_imported: bool) -> None:
    if is_imported:
        raw_data = getattr(segment, "raw_data", None)
        if not isinstance(raw_data, dict):
            return
        refs = raw_data.setdefault("extra_material_refs", [])
        if material_id not in refs:
            refs.append(material_id)
        return

    refs = getattr(segment, "extra_material_refs", None)
    if isinstance(refs, list):
        if material_id not in refs:
            refs.append(material_id)
        return

    setattr(segment, "extra_material_refs", [material_id])


def _resolve_overlay_start_and_duration(project, args: argparse.Namespace) -> Tuple[int, int]:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    if args.start is not None:
        start_us = draft.tim(args.start)
    else:
        last_segment, _track_name = _find_last_video_segment(project)
        start_us = last_segment.target_timerange.start if last_segment is not None else 0
    duration_us = _normalize_duration(project, args.duration, DEFAULT_OVERLAY_DURATION)
    return start_us, duration_us


def _pick_template_text(asset_info: Dict[str, Any], fallback_text: str) -> str:
    texts = asset_info.get("template_texts") or []
    if texts:
        return str(texts[0]).strip() or fallback_text
    return fallback_text


def _fallback_effect_param_instances(draft, params_meta: List[Dict[str, Any]]) -> List[Any]:
    _draft, _EffectMeta, EffectParam, EffectParamInstance = _load_draft_modules()
    instances = []
    for index, param in enumerate(params_meta):
        key = str(param.get("effect_key") or param.get("name") or f"param_{index}")
        default_value = float(param.get("default", 0.0) or 0.0)
        min_value = float(param.get("min", 0.0) or 0.0)
        max_value = float(param.get("max", 1.0) or 1.0)
        meta = EffectParam(key, default_value, min_value, max_value)
        instances.append(EffectParamInstance(meta, index, default_value))
    return instances


def _build_video_effect_from_asset(draft, asset_info: Dict[str, Any], effect_type_name: str) -> Any:
    effect_id = str(asset_info.get("effect_id") or asset_info.get("resource_id") or "")
    resource_id = str(asset_info.get("resource_id") or effect_id)
    title = str(asset_info.get("selected_title") or effect_id or "OnlineEffect")
    params_meta = asset_info.get("effect_adjust_params") or []

    effect = draft.video_segment.VideoEffect.__new__(draft.video_segment.VideoEffect)
    effect.name = title
    effect.global_id = uuid.uuid4().hex
    effect.effect_id = effect_id
    effect.resource_id = resource_id
    effect.effect_type = effect_type_name
    effect.apply_target_type = 2
    effect.adjust_params = _fallback_effect_param_instances(draft, params_meta)
    return effect


def _build_filter_material_from_asset(draft, asset_info: Dict[str, Any]) -> Any:
    _draft, EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    effect_id = str(asset_info.get("effect_id") or asset_info.get("resource_id") or "")
    resource_id = str(asset_info.get("resource_id") or effect_id)
    title = str(asset_info.get("selected_title") or effect_id or "OnlineFilter")

    effect_meta = EffectMeta(title, False, resource_id, effect_id, "", [])
    filter_material = draft.video_segment.Filter.__new__(draft.video_segment.Filter)
    filter_material.global_id = uuid.uuid4().hex
    filter_material.effect_meta = effect_meta
    filter_material.intensity = 1.0
    filter_material.apply_target_type = 2
    return filter_material


def _build_transition_material_from_asset(draft, asset_info: Dict[str, Any]) -> Any:
    effect_id = str(asset_info.get("effect_id") or asset_info.get("resource_id") or "")
    resource_id = str(asset_info.get("resource_id") or effect_id)
    title = str(asset_info.get("selected_title") or effect_id or "OnlineTransition")
    transition_meta = asset_info.get("transition_meta") or {}
    default_duration_s = float(transition_meta.get("defaultDura") or 0.5)
    is_overlap = bool(transition_meta.get("isOverlap", False))

    material = draft.video_segment.Transition.__new__(draft.video_segment.Transition)
    material.name = title
    material.global_id = uuid.uuid4().hex
    material.effect_id = effect_id
    material.resource_id = resource_id
    material.duration = int(round(default_duration_s * 1_000_000))
    material.is_overlap = is_overlap
    return material


def _add_logical_sticker(project, args: argparse.Namespace, asset_info: Dict[str, Any]) -> Tuple[str, str]:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    resource_id = str(asset_info.get("resource_id") or asset_info.get("effect_id") or "")
    if not resource_id:
        raise RuntimeError("Sticker search result is missing resource_id.")

    start_us, duration_us = _resolve_overlay_start_and_duration(project, args)
    _ensure_track(project, draft, draft.TrackType.sticker, (args.track or "").strip() or ASSET_TRACK_DEFAULTS["sticker"])
    track_name = (args.track or "").strip() or ASSET_TRACK_DEFAULTS["sticker"]
    segment = draft.StickerSegment(resource_id, draft.Timerange(start_us, duration_us))
    project.script.add_segment(segment, track_name)
    return "logical_sticker", track_name


def _add_logical_flower(project, args: argparse.Namespace, asset_info: Dict[str, Any]) -> Tuple[str, str]:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    effect_id = str(asset_info.get("effect_id") or asset_info.get("resource_id") or "")
    if not effect_id:
        raise RuntimeError("Flower search result is missing effect_id.")

    start_us, duration_us = _resolve_overlay_start_and_duration(project, args)
    track_name = (args.track or "").strip() or ASSET_TRACK_DEFAULTS["flower"]
    _ensure_track(project, draft, draft.TrackType.text, track_name)
    text = _pick_template_text(asset_info, str(asset_info.get("keyword") or asset_info.get("selected_title") or "花字"))
    segment = draft.TextSegment(
        text,
        draft.Timerange(start_us, duration_us),
        style=draft.TextStyle(size=8.0, align=1),
        border=draft.TextBorder(color=(0.0, 0.0, 0.0), alpha=1.0, width=40.0),
        clip_settings=draft.ClipSettings(transform_y=-0.1),
    )
    segment.add_effect(effect_id)
    project.script.add_segment(segment, track_name)
    return "logical_flower", track_name


def _add_logical_template_text(project, args: argparse.Namespace, asset_info: Dict[str, Any], asset_type: str) -> Tuple[str, str]:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    start_us, duration_us = _resolve_overlay_start_and_duration(project, args)
    track_name = (args.track or "").strip() or ASSET_TRACK_DEFAULTS[asset_type]
    _ensure_track(project, draft, draft.TrackType.text, track_name)

    depend_resources = asset_info.get("depend_resource_list") or []
    texts = asset_info.get("template_texts") or []
    text = str(texts[0]).strip() if texts else str(asset_info.get("selected_title") or asset_info.get("keyword") or "模板文字")

    segment = draft.TextSegment(
        text,
        draft.Timerange(start_us, duration_us),
        style=draft.TextStyle(size=8.0, align=1, auto_wrapping=(asset_type == "subtitle_template")),
        border=draft.TextBorder(color=(0.0, 0.0, 0.0), alpha=1.0, width=40.0),
        clip_settings=draft.ClipSettings(transform_y=-0.1 if asset_type == "text_template" else -0.8),
    )

    bubble_dep = next((dep for dep in depend_resources if str(dep.get("type") or "") in {"text", "default"}), None)
    flower_dep = next((dep for dep in depend_resources if str(dep.get("type") or "") == "flower"), None)
    if bubble_dep:
        bubble_resource_id = str(bubble_dep.get("resource_id") or "")
        if bubble_resource_id:
            segment.add_bubble(bubble_resource_id, bubble_resource_id)
    if flower_dep:
        flower_resource_id = str(flower_dep.get("resource_id") or "")
        if flower_resource_id:
            segment.add_effect(flower_resource_id)

    project.script.add_segment(segment, track_name)
    return f"logical_{asset_type}", track_name


def _add_logical_video_effect(project, args: argparse.Namespace, asset_info: Dict[str, Any], effect_type_name: str) -> Tuple[str, str]:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    start_us, duration_us = _resolve_overlay_start_and_duration(project, args)
    track_name = (args.track or "").strip() or ASSET_TRACK_DEFAULTS["effect"]
    _ensure_track(project, draft, draft.TrackType.effect, track_name)

    effect_segment = draft.effect_segment.EffectSegment.__new__(draft.effect_segment.EffectSegment)
    effect_segment.effect_inst = _build_video_effect_from_asset(draft, asset_info, effect_type_name)
    draft.segment.BaseSegment.__init__(effect_segment, effect_segment.effect_inst.global_id, draft.Timerange(start_us, duration_us))

    project.script.tracks[track_name].add_segment(effect_segment)
    project.script.duration = max(project.script.duration, start_us + duration_us)
    project.script.materials.video_effects.append(effect_segment.effect_inst)
    return f"logical_{effect_type_name}", track_name


def _add_logical_filter(project, args: argparse.Namespace, asset_info: Dict[str, Any]) -> Tuple[str, str]:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    start_us, duration_us = _resolve_overlay_start_and_duration(project, args)
    track_name = (args.track or "").strip() or ASSET_TRACK_DEFAULTS["filter"]
    _ensure_track(project, draft, draft.TrackType.filter, track_name)

    filter_segment = draft.effect_segment.FilterSegment.__new__(draft.effect_segment.FilterSegment)
    filter_segment.material = _build_filter_material_from_asset(draft, asset_info)
    draft.segment.BaseSegment.__init__(filter_segment, filter_segment.material.global_id, draft.Timerange(start_us, duration_us))

    project.script.tracks[track_name].add_segment(filter_segment)
    project.script.duration = max(project.script.duration, start_us + duration_us)
    project.script.materials.filters.append(filter_segment.material)
    return "logical_filter", track_name


def _add_logical_transition(project, args: argparse.Namespace, asset_info: Dict[str, Any]) -> Tuple[str, str]:
    draft, _EffectMeta, _EffectParam, _EffectParamInstance = _load_draft_modules()
    segments = _collect_video_track_segments(project)
    if len(segments) < 2:
        raise RuntimeError("Transition import requires at least two video segments already present in the draft.")

    requested_start_us = draft.tim(args.start) if args.start is not None else None
    target_index = 0
    if requested_start_us is not None:
        for index, (_track_name, segment, _is_imported) in enumerate(segments[:-1]):
            if segment.target_timerange.end >= requested_start_us:
                target_index = index
                break
        else:
            target_index = len(segments) - 2

    track_name, segment, is_imported = segments[target_index]
    existing_refs: List[str] = []
    if is_imported:
        raw_data = getattr(segment, "raw_data", None)
        if isinstance(raw_data, dict):
            existing_refs = _safe_list(raw_data.get("extra_material_refs"))
    else:
        existing_refs = list(getattr(segment, "extra_material_refs", []) or [])

    existing_transition_ids = {
        str(item.get("id") or "")
        for item in _safe_list(getattr(project.script, "imported_materials", {}).get("transitions"))
        if isinstance(item, dict)
    }
    existing_transition_ids.update(
        getattr(transition, "global_id", "")
        for transition in getattr(project.script.materials, "transitions", []) or []
    )
    if any(ref in existing_transition_ids for ref in existing_refs):
        raise RuntimeError(f"Video segment on track '{track_name}' already has a transition.")

    transition = _build_transition_material_from_asset(draft, asset_info)
    if not is_imported:
        setattr(segment, "transition", transition)
    _append_segment_extra_material_ref(segment, transition.global_id, is_imported)
    project.script.materials.transitions.append(transition)
    return "logical_transition", track_name


def _import_logical_asset(project, args: argparse.Namespace, asset_info: Dict[str, Any]) -> Optional[Tuple[str, str]]:
    asset_type = str(asset_info.get("asset_type") or "")
    if asset_type == "sticker":
        return _add_logical_sticker(project, args, asset_info)
    if asset_type == "flower":
        return _add_logical_flower(project, args, asset_info)
    if asset_type == "effect":
        return _add_logical_video_effect(project, args, asset_info, "video_effect")
    if asset_type == "face_prop":
        return _add_logical_video_effect(project, args, asset_info, "face_effect")
    if asset_type == "filter":
        return _add_logical_filter(project, args, asset_info)
    if asset_type == "transition":
        return _add_logical_transition(project, args, asset_info)
    if asset_type in {"text_template", "subtitle_template"}:
        return _add_logical_template_text(project, args, asset_info, asset_type)
    return None


def _import_into_project(args: argparse.Namespace, asset_info: Dict[str, Any]) -> Dict[str, Any]:
    JyProject, _skill_root = _load_jianying_project_class()
    project = JyProject(
        args.project,
        width=args.width,
        height=args.height,
        drafts_root=args.drafts_root or None,
        overwrite=bool(args.overwrite),
    )

    asset_type = asset_info["asset_type"]
    downloaded_path = str(asset_info.get("downloaded_path") or "").strip()
    media_path = Path(downloaded_path).resolve() if downloaded_path else None
    media_kind = _detect_local_media_kind(media_path) if media_path else str(asset_info.get("media_kind") or "")
    track_name = (args.track or "").strip() or ASSET_TRACK_DEFAULTS.get(asset_type, "VideoTrack")
    duration = args.duration
    segment = None
    imported = False
    message = ""
    import_mode = ""

    logical_result = _import_logical_asset(project, args, asset_info)
    if logical_result is not None:
        import_mode, track_name = logical_result
        imported = True
        if asset_info.get("download_error"):
            message = f"Logical import succeeded; download fallback failed: {asset_info['download_error']}"
    elif media_kind == "audio" and media_path is not None:
        segment = project.add_audio_safe(
            str(media_path),
            start_time=args.start,
            duration=duration,
            track_name=track_name,
        )
        imported = segment is not None
        import_mode = "add_audio_safe"
    elif media_kind in {"video", "image"} and media_path is not None:
        if media_kind == "image" and not duration:
            duration = "3s"
        segment = project.add_media_safe(
            str(media_path),
            start_time=args.start,
            duration=duration,
            track_name=track_name,
        )
        imported = segment is not None
        import_mode = "add_media_safe"
    else:
        if downloaded_path:
            suffix = media_path.suffix if media_path is not None else "unknown"
            message = (
                f"Asset was downloaded, but this file type is not auto-imported yet: "
                f"{suffix or 'unknown'}"
            )
            if media_kind == "archive":
                message += ". Packaged zip-like materials are kept on disk for now."
        else:
            message = asset_info.get("download_error") or "No downloadable media file and no logical import route is available yet."
        import_mode = "downloaded_only"

    if import_mode == "downloaded_only":
        return {
            **asset_info,
            "project_name": args.project,
            "track_name": track_name,
            "import_mode": import_mode,
            "imported": False,
            "draft_path": "",
            "message": message,
        }

    if not imported:
        if downloaded_path:
            raise RuntimeError(f"Import failed for {media_path}")
        raise RuntimeError("Import failed for logical online asset.")

    save_result = project.save() or {}
    return {
        **asset_info,
        "project_name": args.project,
        "track_name": track_name,
        "import_mode": import_mode,
        "imported": True,
        "draft_path": str(Path(save_result.get("draft_path", "")).resolve())
        if save_result.get("draft_path")
        else "",
        "message": message,
    }


def main() -> int:
    _configure_stdio()
    parser = _build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    online = None
    try:
        online = _load_online_modules()
        del online
    except Exception:
        pass

    try:
        if args.command == "resolve-online-asset":
            asset_info = _search_and_download(args)
            _emit_result(_ok("ok", asset_info), args.json)
            return 0

        if args.command == "add-online-asset":
            asset_info = _search_and_download(args)
            result = _import_into_project(args, asset_info)
            if result.get("import_mode") == "downloaded_only":
                _emit_result(_ok("downloaded_only", result, result.get("message", "")), args.json)
                return 0
            _emit_result(_ok("ok", result), args.json)
            return 0

        _emit_result(_fail("unknown_command", f"Unknown command: {args.command}"), args.json)
        return 1

    except Exception as exc:  # noqa: BLE001
        online = _load_online_modules()
        cookie_error = online["errors"]["cookie"]
        online_error = online["errors"]["base"]

        if isinstance(exc, cookie_error):
            payload = _fail(
                "cookie_required",
                str(exc),
                {"cookie_template": str(online["cookie_example_path"])},
            )
            _emit_result(payload, args.json)
            return 2

        if isinstance(exc, (ValueError, online_error)):
            _emit_result(_fail("runtime_error", str(exc)), args.json)
            return 1

        _emit_result(_fail("unexpected_error", str(exc)), args.json)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
