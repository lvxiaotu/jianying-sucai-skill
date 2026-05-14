import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests

from jy_online_config import get_candidate_pool_dir, get_cover_cache_dir


LANDSCAPE_RATIO = 16 / 9
PORTRAIT_RATIO = 9 / 16
RATIO_EPSILON = 0.16


def _safe_json_loads(text: Any) -> Dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        return {}
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _safe_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def _safe_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _dedupe_keep_order(values: Iterable[str]) -> List[str]:
    result: List[str] = []
    seen = set()
    for value in values:
        normalized = value.strip()
        if not normalized:
            continue
        lowered = normalized.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        result.append(normalized)
    return result


def expand_keywords(keyword: str, asset_type: str) -> List[str]:
    base = _normalize_text(keyword)
    if not base:
        return []

    expanded = [base]
    if asset_type in {"video_material", "official_material"}:
        expanded.extend(
            [
                f"{base} 绚丽",
                f"{base} 慢动作",
                f"{base} 4k",
                f"{base} 高清",
                f"{base} cinematic",
            ]
        )
    elif asset_type in {"image_material"}:
        expanded.extend(
            [
                f"{base} 高清",
                f"{base} 质感",
                f"{base} 构图",
            ]
        )
    else:
        expanded.extend(
            [
                f"{base} 热门",
                f"{base} 精品",
            ]
        )
    return _dedupe_keep_order(expanded)


def extract_title(item: Dict[str, Any]) -> str:
    common_attr = _safe_dict(item.get("common_attr"))
    for candidate in (
        common_attr.get("title"),
        item.get("title"),
        item.get("short_title"),
        item.get("name"),
    ):
        text = _normalize_text(candidate)
        if text:
            return text
    return ""


def extract_author_name(item: Dict[str, Any]) -> str:
    author = item.get("author")
    if isinstance(author, dict):
        return _normalize_text(author.get("name"))
    return _normalize_text(author)


def extract_resource_id(item: Dict[str, Any]) -> str:
    common_attr = _safe_dict(item.get("common_attr"))
    for candidate in (
        common_attr.get("resource_id"),
        common_attr.get("id"),
        item.get("resource_id"),
        item.get("id"),
        item.get("web_id"),
    ):
        text = _normalize_text(candidate)
        if text:
            return text
    return ""


def extract_effect_id(item: Dict[str, Any]) -> str:
    common_attr = _safe_dict(item.get("common_attr"))
    for candidate in (
        common_attr.get("effect_id"),
        item.get("effect_id"),
        common_attr.get("id"),
        item.get("id"),
    ):
        text = _normalize_text(candidate)
        if text:
            return text
    return ""


def extract_item_id(item: Dict[str, Any]) -> str:
    common_attr = _safe_dict(item.get("common_attr"))
    for candidate in (common_attr.get("id"), item.get("id"), item.get("web_id")):
        text = _normalize_text(candidate)
        if text:
            return text
    return ""


def extract_paid_type(item: Dict[str, Any]) -> str:
    paid_type = _normalize_text(item.get("paid_type")).lower()
    if paid_type:
        return paid_type
    common_attr = _safe_dict(item.get("common_attr"))
    business_info = _safe_dict(common_attr.get("business_info"))
    json_str = _normalize_text(business_info.get("json_str")).lower()
    if '"paid_mode":"free"' in json_str or '"is_vip":false' in json_str:
        return "free"
    if '"is_vip":true' in json_str or '"paid_mode":"subscribe"' in json_str:
        return "subscribe"
    return ""


def extract_cover_urls(item: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    common_attr = _safe_dict(item.get("common_attr"))
    cover_url = common_attr.get("cover_url")
    if isinstance(cover_url, dict):
        for key in ("hd", "large", "medium", "thumb", "small", "static_img"):
            value = cover_url.get(key)
            if isinstance(value, str) and value.startswith("http"):
                urls.append(value)

    top_cover = item.get("cover_url")
    if isinstance(top_cover, dict):
        for key in ("hd", "large", "medium", "thumb", "small", "static_img"):
            value = top_cover.get(key)
            if isinstance(value, str) and value.startswith("http"):
                urls.append(value)

    for media_key in ("image", "video", "audio_effect", "special_effect", "filter", "sticker"):
        media = item.get(media_key)
        if isinstance(media, dict):
            large_image = media.get("large_image")
            if isinstance(large_image, dict):
                value = large_image.get("image_url")
                if isinstance(value, str) and value.startswith("http"):
                    urls.append(value)
    return _dedupe_keep_order(urls)


def extract_preview_urls(item: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    for candidate in (
        item.get("preview_url"),
        item.get("template_url"),
        item.get("draft_package_url"),
        item.get("video_url"),
    ):
        if isinstance(candidate, str) and candidate.startswith("http"):
            urls.append(candidate)

    for media_key in ("video", "image", "audio_effect", "special_effect", "filter", "sticker"):
        media = item.get(media_key)
        if not isinstance(media, dict):
            continue
        for candidate in (
            media.get("url"),
            media.get("preview_url"),
        ):
            if isinstance(candidate, str) and candidate.startswith("http"):
                urls.append(candidate)

        origin_video = media.get("origin_video")
        if isinstance(origin_video, dict):
            candidate = origin_video.get("video_url") or origin_video.get("url")
            if isinstance(candidate, str) and candidate.startswith("http"):
                urls.append(candidate)

        transcoded_video = media.get("transcoded_video")
        if isinstance(transcoded_video, dict):
            for value in transcoded_video.values():
                if not isinstance(value, dict):
                    continue
                candidate = value.get("video_url") or value.get("url")
                if isinstance(candidate, str) and candidate.startswith("http"):
                    urls.append(candidate)

    common_attr = _safe_dict(item.get("common_attr"))
    item_urls = common_attr.get("item_urls")
    if isinstance(item_urls, list):
        for candidate in item_urls:
            if isinstance(candidate, str) and candidate.startswith("http"):
                urls.append(candidate)
    download_info = common_attr.get("download_info")
    if isinstance(download_info, dict):
        candidate = download_info.get("url")
        if isinstance(candidate, str) and candidate.startswith("http"):
            urls.append(candidate)

    return _dedupe_keep_order(urls)


def _extract_video_meta(video: Dict[str, Any]) -> Dict[str, Any]:
    origin = _safe_dict(video.get("origin_video"))
    transcoded = _safe_dict(video.get("transcoded_video"))

    best_variant: Dict[str, Any] = {}
    best_area = -1
    variants: List[Dict[str, Any]] = []
    for key, value in transcoded.items():
        if not isinstance(value, dict):
            continue
        width = int(value.get("width") or 0)
        height = int(value.get("height") or 0)
        area = width * height
        variant = {
            "key": key,
            "url": _normalize_text(value.get("video_url") or value.get("url")),
            "format": _normalize_text(value.get("format")),
            "definition": _normalize_text(value.get("definition") or key),
            "width": width,
            "height": height,
            "size": int(value.get("size") or 0),
        }
        variants.append(variant)
        if area > best_area:
            best_area = area
            best_variant = variant

    if not best_variant and origin:
        best_variant = {
            "key": "origin",
            "url": _normalize_text(origin.get("video_url") or origin.get("url")),
            "format": _normalize_text(origin.get("format")),
            "definition": _normalize_text(origin.get("definition") or "origin"),
            "width": int(origin.get("width") or 0),
            "height": int(origin.get("height") or 0),
            "size": int(origin.get("size") or 0),
        }

    duration_ms = int(video.get("duration_ms") or 0)
    if duration_ms <= 0 and video.get("duration"):
        duration_ms = int(round(float(video.get("duration") or 0) * 1000))

    return {
        "origin_video_url": _normalize_text(origin.get("video_url") or origin.get("url")),
        "origin_format": _normalize_text(origin.get("format")),
        "origin_width": int(origin.get("width") or 0),
        "origin_height": int(origin.get("height") or 0),
        "origin_size": int(origin.get("size") or 0),
        "best_variant": best_variant,
        "variants": variants,
        "duration_ms": duration_ms,
        "video_id": _normalize_text(video.get("video_id")),
    }


def _extract_image_meta(image: Dict[str, Any]) -> Dict[str, Any]:
    large_image = _safe_dict(image.get("large_image"))
    width = int(large_image.get("width") or image.get("width") or 0)
    height = int(large_image.get("height") or image.get("height") or 0)
    return {
        "image_url": _normalize_text(large_image.get("image_url") or image.get("url")),
        "width": width,
        "height": height,
        "size": int(image.get("size") or 0),
    }


def infer_media_kind(item: Dict[str, Any], asset_type: str = "") -> str:
    if asset_type == "video_material":
        return "video"
    if asset_type == "image_material":
        return "image"
    if asset_type in {"music", "audio_effect"}:
        return "audio"
    if isinstance(item.get("video"), dict):
        return "video"
    if isinstance(item.get("image"), dict):
        return "image"
    if isinstance(item.get("audio_effect"), dict) or item.get("preview_url"):
        return "audio"
    return "logical"


def extract_dimensions(item: Dict[str, Any], asset_type: str = "") -> Dict[str, int]:
    common_attr = _safe_dict(item.get("common_attr"))
    width = 0
    height = 0

    video = item.get("video")
    if isinstance(video, dict):
        meta = _extract_video_meta(video)
        best_variant = _safe_dict(meta.get("best_variant"))
        width = int(best_variant.get("width") or meta.get("origin_width") or 0)
        height = int(best_variant.get("height") or meta.get("origin_height") or 0)
    elif isinstance(item.get("image"), dict):
        image_meta = _extract_image_meta(item.get("image"))
        width = int(image_meta.get("width") or 0)
        height = int(image_meta.get("height") or 0)

    if width <= 0 or height <= 0:
        aspect_ratio = common_attr.get("aspect_ratio")
        if isinstance(aspect_ratio, (int, float)) and aspect_ratio > 0:
            width = width or int(round(aspect_ratio * 1000))
            height = height or 1000

    return {"width": width, "height": height}


def extract_duration_ms(item: Dict[str, Any]) -> int:
    if isinstance(item.get("video"), dict):
        return int(_extract_video_meta(item["video"]).get("duration_ms") or 0)
    if isinstance(item.get("audio_effect"), dict):
        value = int(item["audio_effect"].get("duration_ms") or 0)
        if value > 0:
            return value
        seconds = float(item["audio_effect"].get("duration") or 0)
        return int(round(seconds * 1000))
    if isinstance(item.get("duration"), (int, float)):
        seconds = float(item.get("duration") or 0)
        if seconds > 0:
            return int(round(seconds * 1000))
    return 0


def extract_aspect_ratio(item: Dict[str, Any], asset_type: str = "") -> float:
    dimensions = extract_dimensions(item, asset_type)
    width = dimensions["width"]
    height = dimensions["height"]
    if width > 0 and height > 0:
        return width / height
    common_attr = _safe_dict(item.get("common_attr"))
    aspect_ratio = common_attr.get("aspect_ratio")
    if isinstance(aspect_ratio, (int, float)) and aspect_ratio > 0:
        return float(aspect_ratio)
    return 0.0


def classify_orientation(aspect_ratio: float) -> str:
    if aspect_ratio <= 0:
        return "unknown"
    if abs(aspect_ratio - LANDSCAPE_RATIO) <= RATIO_EPSILON or aspect_ratio > 1.0:
        return "landscape"
    if abs(aspect_ratio - PORTRAIT_RATIO) <= RATIO_EPSILON or aspect_ratio < 1.0:
        return "portrait"
    return "square"


def normalize_candidate(
    item: Dict[str, Any],
    *,
    query: str,
    asset_type: str,
    search_type: str,
    fallback_index: int,
) -> Dict[str, Any]:
    media_kind = infer_media_kind(item, asset_type)
    dimensions = extract_dimensions(item, asset_type)
    aspect_ratio = extract_aspect_ratio(item, asset_type)
    video_meta = _extract_video_meta(item["video"]) if isinstance(item.get("video"), dict) else {}
    image_meta = _extract_image_meta(item["image"]) if isinstance(item.get("image"), dict) else {}
    common_attr = _safe_dict(item.get("common_attr"))

    return {
        "query": query,
        "asset_type": asset_type,
        "search_type": search_type,
        "fallback_index": fallback_index,
        "title": extract_title(item),
        "author_name": extract_author_name(item),
        "resource_id": extract_resource_id(item),
        "effect_id": extract_effect_id(item),
        "item_id": extract_item_id(item),
        "media_kind": media_kind,
        "paid_type": extract_paid_type(item),
        "duration_ms": extract_duration_ms(item),
        "width": dimensions["width"],
        "height": dimensions["height"],
        "aspect_ratio": aspect_ratio,
        "orientation": classify_orientation(aspect_ratio),
        "cover_urls": extract_cover_urls(item),
        "preview_urls": extract_preview_urls(item),
        "favorite_count": int(_safe_dict(common_attr.get("statistics")).get("favorite_count") or 0),
        "review_status": int(_safe_dict(common_attr.get("review_info")).get("review_status") or 0),
        "effect_type": int(common_attr.get("effect_type") or 0),
        "video_meta": video_meta,
        "image_meta": image_meta,
        "raw_item": item,
    }


def dedupe_candidates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    seen = set()
    for candidate in candidates:
        dedupe_key = (
            _normalize_text(candidate.get("resource_id")),
            _normalize_text(candidate.get("effect_id")),
            _normalize_text(candidate.get("item_id")),
            _normalize_text(candidate.get("title")).lower(),
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        result.append(candidate)
    return result


def parse_duration_ms(text: str) -> int:
    value = _normalize_text(text)
    if not value:
        return 0
    if re.fullmatch(r"\d+", value):
        return int(value) * 1000
    matched = re.fullmatch(r"(\d+(?:\.\d+)?)(ms|s|m)", value.lower())
    if not matched:
        return 0
    amount = float(matched.group(1))
    unit = matched.group(2)
    if unit == "ms":
        return int(round(amount))
    if unit == "s":
        return int(round(amount * 1000))
    if unit == "m":
        return int(round(amount * 60_000))
    return 0


def orientation_to_ratio_bucket(value: str) -> str:
    normalized = _normalize_text(value).lower()
    if normalized in {"landscape", "horizontal", "16:9", "16x9", "横屏"}:
        return "landscape"
    if normalized in {"portrait", "vertical", "9:16", "9x16", "竖屏"}:
        return "portrait"
    if normalized in {"square", "1:1"}:
        return "square"
    return ""


def filter_candidates(
    candidates: List[Dict[str, Any]],
    *,
    min_height: int = 720,
    min_duration_ms: int = 0,
    orientation: str = "",
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    ratio_bucket = orientation_to_ratio_bucket(orientation)
    stats = {
        "before": len(candidates),
        "filtered_low_resolution": 0,
        "filtered_short_duration": 0,
        "filtered_orientation": 0,
        "after": 0,
    }

    filtered: List[Dict[str, Any]] = []
    for candidate in candidates:
        media_kind = _normalize_text(candidate.get("media_kind"))
        height = int(candidate.get("height") or 0)
        width = int(candidate.get("width") or 0)
        duration_ms = int(candidate.get("duration_ms") or 0)
        candidate_orientation = _normalize_text(candidate.get("orientation"))

        if media_kind in {"video", "image"} and width > 0 and height > 0 and max(width, height) < min_height:
            stats["filtered_low_resolution"] += 1
            continue

        if min_duration_ms > 0 and media_kind == "video" and duration_ms > 0 and duration_ms < min_duration_ms:
            stats["filtered_short_duration"] += 1
            continue

        if ratio_bucket and media_kind in {"video", "image"} and candidate_orientation not in {ratio_bucket, "unknown"}:
            stats["filtered_orientation"] += 1
            continue

        filtered.append(candidate)

    stats["after"] = len(filtered)
    return filtered, stats


def score_candidate(candidate: Dict[str, Any], *, keyword: str, preferred_orientation: str = "") -> float:
    score = 0.0
    title = _normalize_text(candidate.get("title")).lower()
    keyword_lower = _normalize_text(keyword).lower()
    if title == keyword_lower:
        score += 300.0
    elif keyword_lower and keyword_lower in title:
        score += 180.0

    query = _normalize_text(candidate.get("query")).lower()
    if query == keyword_lower:
        score += 40.0
    elif keyword_lower and keyword_lower in query:
        score += 10.0

    paid_type = _normalize_text(candidate.get("paid_type"))
    if paid_type == "free":
        score += 40.0
    elif paid_type == "subscribe":
        score -= 20.0

    duration_ms = int(candidate.get("duration_ms") or 0)
    if duration_ms > 0:
        score += min(duration_ms / 1000.0, 60.0)

    width = int(candidate.get("width") or 0)
    height = int(candidate.get("height") or 0)
    if width > 0 and height > 0:
        score += min(max(width, height) / 100.0, 50.0)

    if candidate.get("preview_urls"):
        score += 15.0
    if candidate.get("cover_urls"):
        score += 15.0

    score += min(int(candidate.get("favorite_count") or 0) / 1000.0, 20.0)

    if preferred_orientation:
        wanted = orientation_to_ratio_bucket(preferred_orientation)
        got = _normalize_text(candidate.get("orientation"))
        if wanted and got == wanted:
            score += 35.0

    if int(candidate.get("review_status") or 0) == 100:
        score += 5.0

    fallback_index = int(candidate.get("fallback_index") or 0)
    score -= fallback_index * 0.01
    return score


def rank_candidates(candidates: List[Dict[str, Any]], *, keyword: str, preferred_orientation: str = "") -> List[Dict[str, Any]]:
    ranked = []
    for candidate in candidates:
        enriched = dict(candidate)
        enriched["score"] = score_candidate(candidate, keyword=keyword, preferred_orientation=preferred_orientation)
        ranked.append(enriched)
    ranked.sort(key=lambda item: item.get("score", 0.0), reverse=True)
    return ranked


def save_cover_candidates(
    candidates: List[Dict[str, Any]],
    *,
    session: Optional[requests.Session] = None,
    verify_ssl: bool = True,
    headers: Optional[Dict[str, str]] = None,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    cover_dir = get_cover_cache_dir()
    saved: List[Dict[str, Any]] = []
    current_session = session or requests.Session()
    request_headers = dict(headers or {})

    for index, candidate in enumerate(candidates[:limit]):
        cover_urls = candidate.get("cover_urls") or []
        if not cover_urls:
            continue
        url = _normalize_text(cover_urls[0])
        if not url:
            continue
        suffix = Path(url.split("?", 1)[0]).suffix or ".jpg"
        stem = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
        target = cover_dir / f"{index + 1:02d}_{stem}{suffix}"
        if not target.exists():
            response = current_session.get(url, timeout=20, verify=verify_ssl, headers=request_headers)
            response.raise_for_status()
            target.write_bytes(response.content)
        saved.append(
            {
                "resource_id": candidate.get("resource_id", ""),
                "title": candidate.get("title", ""),
                "cover_url": url,
                "cover_path": str(target.resolve()),
            }
        )
    return saved


def save_candidate_pool_snapshot(payload: Dict[str, Any], *, keyword: str, asset_type: str) -> str:
    pool_dir = get_candidate_pool_dir()
    digest = hashlib.sha1(f"{asset_type}|{keyword}|{len(payload.get('candidates') or [])}".encode("utf-8")).hexdigest()[:12]
    filename = f"{asset_type}_{digest}.json"
    target = pool_dir / filename
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(target.resolve())
