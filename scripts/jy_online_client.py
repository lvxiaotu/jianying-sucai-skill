import copy
import json
import mimetypes
import re
import urllib.parse
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests
import urllib3

from jy_online_config import (
    DOWNLOAD_DIR,
    ensure_cookie_template,
    ensure_runtime_dirs,
    get_download_dir_for_type,
)
from jy_capture_templates import load_capture_template
from jy_online_errors import ApiResponseError, CookieRequiredError


COMMON_QUERY = {
    "effect_sdk_version": "21.2.0",
    "channel": "jianyingpro_0",
    "aid": "3704",
    "device_id": "7012563561417",
    "version_name": "10.5.0",
    "language": "zh-Hans",
    "region": "CN",
    "device_platform": "windows",
    "biz_id": "2",
    "version_code_num": "656640",
    "device_type": "x86_64",
}


VIDEO_MATERIAL_QUERY_OVERRIDE = {
    "effect_sdk_version": "21.3.0",
    "channel": "jianyingpro_0",
    "aid": "3704",
    "opengl_version": "3.3",
    "device_id": "7012563561417",
    "cpu": "12th Gen Intel(R) Core(TM) i5-12600KF",
    "version_name": "10.6.0",
    "language": "zh-Hans",
    "region": "CN",
    "version_code": "10.6.0",
    "device_platform": "windows",
    "biz_id": "2",
    "subdivision_id": "",
    "gpu": "NVIDIA GeForce RTX 4060",
    "version_code_num": "656896",
    "device_type": "x86_64",
    "device_info": (
        "{\"cpu\":\"12th Gen Intel(R) Core(TM) i5-12600KF\","
        "\"gpu\":\"NVIDIA GeForce RTX 4060\","
        "\"nv_driver_branch_version\":\"591.86\","
        "\"os_version\":\"10.0.26200\","
        "\"pc_gl_driver_version\":\"32.0.15.9186\","
        "\"pc_gl_vendor\":\"NVIDIA\","
        "\"pc_gl_version\":\"3.3\","
        "\"version_code\":\"656896\"}"
    ),
}


SEARCH_TYPES: Dict[str, Dict[str, Any]] = {
    "audio_effect": {"kind": "effect", "effect_type": 3},
    "flower": {"kind": "effect", "effect_type": 1},
    "sticker": {"kind": "effect", "effect_type": 2},
    "effect": {"kind": "effect", "effect_type": 7},
    "face_prop": {"kind": "effect", "effect_type": 8},
    "transition": {"kind": "effect", "effect_type": 19},
    "text_template": {"kind": "effect", "effect_type": 6, "scene": "vimo_text-template"},
    "subtitle_template": {"kind": "effect", "effect_type": 48, "scene": "vimo_subtitle-template"},
    "filter": {"kind": "effect", "effect_type": 12},
    "official_material": {"kind": "effect", "effect_type": 201, "scene": "material_lib_c_v2"},
    "video_material": {
        "kind": "effect",
        "effect_type": 201,
        "scene": "material_lib_c_v2",
        "query_override": VIDEO_MATERIAL_QUERY_OVERRIDE,
        "header_override": {"appvr": "10.6.0"},
    },
    "music": {"kind": "music"},
    "template": {"kind": "template"},
}


class JyOnlineClient:
    def __init__(self, cookie_config: Optional[Dict[str, Any]] = None, timeout: int = 20) -> None:
        ensure_runtime_dirs()
        self.timeout = timeout
        self.cookie_config = cookie_config or {"cookie": "", "headers": {}}
        self.verify_ssl = bool(self.cookie_config.get("verify_ssl", True))
        self.default_headers = dict(self.cookie_config.get("default_headers", {}))
        self.global_headers = dict(self.cookie_config.get("headers", {}))
        self.auth = dict(self.cookie_config.get("auth", {}))
        self.replicate_auth = dict(self.cookie_config.get("replicate_auth", {}))
        self.capture_templates = {
            "effect": load_capture_template("effect"),
            "music": load_capture_template("music"),
            "template": load_capture_template("template"),
        }
        self.session = requests.Session()
        if not self.verify_ssl:
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        self.cookie_header = str(self.auth.get("cookie") or "")
        self.replicate_cookie_header = str(self.replicate_auth.get("cookie") or self.cookie_header)

    def search(self, keyword: str, asset_type: str, count: int = 20, offset: int = 0) -> Dict[str, Any]:
        if asset_type not in SEARCH_TYPES:
            raise ApiResponseError(f"Unsupported search type: {asset_type}")
        route = SEARCH_TYPES[asset_type]
        if route["kind"] == "effect":
            return self._search_effect(keyword, route, count, offset)
        if route["kind"] == "music":
            return self._search_music(keyword, count, offset)
        if route["kind"] == "template":
            return self._search_template(keyword, count, offset)
        raise ApiResponseError(f"Unknown route kind: {route['kind']}")

    def download_from_manifest(self, manifest: Dict[str, Any], index: int = 0, output_dir: str = "") -> Path:
        items = manifest.get("items") or []
        if not items:
            raise ApiResponseError("Manifest has no items to download.")
        if index < 0 or index >= len(items):
            raise ApiResponseError(f"Index out of range: {index}")

        item = items[index]
        url = self._extract_download_url(item)
        if not url:
            raise ApiResponseError("No downloadable URL found in the selected result.")

        asset_type = str(manifest.get("asset_type") or manifest.get("type") or "misc")
        target_dir = Path(output_dir) if output_dir else get_download_dir_for_type(asset_type)
        target_dir.mkdir(parents=True, exist_ok=True)

        headers = dict(self.global_headers)
        if self.cookie_header:
            headers["Cookie"] = self.cookie_header
        response = self.session.get(url, timeout=self.timeout, stream=True, verify=self.verify_ssl, headers=headers)
        response.raise_for_status()
        filename = self._build_filename(item, url, response.headers, asset_type)
        target_path = self._allocate_target_path(target_dir, filename)
        with target_path.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=65536):
                if chunk:
                    handle.write(chunk)
        return target_path

    def _search_effect(self, keyword: str, route: Dict[str, Any], count: int, offset: int) -> Dict[str, Any]:
        template = self.capture_templates["effect"]
        body = copy.deepcopy(template["body"])
        body["count"] = count
        body["offset"] = offset
        body["query"] = keyword
        body["search_id"] = ""
        body["effect_type"] = route["effect_type"]
        body.setdefault("search_option", {})
        body["search_option"]["scene"] = route.get("scene", "")
        query = dict(template["query"])
        query.update(route.get("query_override") or {})
        headers = dict(template["headers"])
        headers.update(route.get("header_override") or {})
        payload = self._post_json(template["url"], body, query, extra_headers=headers)
        data = payload.get("data") or {}
        items = data.get("effect_item_list") or []
        return {
            "type": "effect",
            "asset_type": self._find_asset_type_by_route(route),
            "keyword": keyword,
            "items": items,
            "pagination": {
                "has_more": data.get("has_more", False),
                "next_offset": data.get("next_offset", 0),
                "search_id": data.get("search_id", ""),
            },
        }

    def _search_music(self, keyword: str, count: int, offset: int) -> Dict[str, Any]:
        template = self.capture_templates["music"]
        body = copy.deepcopy(template["body"])
        body["count"] = count
        body["keyword"] = keyword
        body["offset"] = offset
        payload = self._post_json(template["url"], body, template["query"], extra_headers=template["headers"])
        response_blob = payload.get("response")
        if isinstance(response_blob, str):
            response_blob = json.loads(response_blob)
        if not isinstance(response_blob, dict):
            raise ApiResponseError("Music search response is missing the nested response payload.")
        return {
            "type": "music",
            "asset_type": "music",
            "keyword": keyword,
            "items": response_blob.get("songs") or [],
            "pagination": {
                "has_more": response_blob.get("has_more", False),
                "next_offset": response_blob.get("next_offset", 0),
                "search_id": response_blob.get("search_id", ""),
            },
        }

    def _search_template(self, keyword: str, count: int, offset: int) -> Dict[str, Any]:
        template = self.capture_templates["template"]
        body = copy.deepcopy(template["body"])
        body["count"] = count
        body["cursor"] = offset
        body["keyword"] = keyword
        body["search_id"] = ""
        payload = self._post_json(template["url"], body, template["query"], extra_headers=template["headers"])
        data = payload.get("data") or {}
        return {
            "type": "template",
            "asset_type": "template",
            "keyword": keyword,
            "items": data.get("template_list") or [],
            "pagination": {
                "has_more": data.get("has_more", False),
                "next_cursor": data.get("next_cursor", 0),
                "search_id": data.get("search_id", ""),
            },
        }

    def _post_json(
        self,
        url: str,
        body: Dict[str, Any],
        query: Dict[str, Any],
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        headers: Dict[str, str] = dict(self.default_headers)
        if extra_headers:
            headers.update({k: v for k, v in extra_headers.items() if k.lower() not in {"host", "connection", "content-length", "cookie"}})

        headers.update(self.global_headers)

        lower_url = url.lower()
        if "pc/search/templates" in lower_url:
            if self.replicate_cookie_header:
                headers["Cookie"] = self.replicate_cookie_header
            if self.replicate_auth.get("x_neptune") and "X-Neptune" not in headers:
                headers["X-Neptune"] = str(self.replicate_auth["x_neptune"])
        else:
            if self.cookie_header:
                headers["Cookie"] = self.cookie_header

        response = self.session.post(
            url,
            params=query,
            json=body,
            headers=headers,
            timeout=self.timeout,
            verify=self.verify_ssl,
        )
        if response.status_code in (401, 403):
            self._raise_cookie_required(f"HTTP {response.status_code} while requesting {url}")
        response.raise_for_status()

        text = response.text.strip()
        if not text:
            self._raise_cookie_required(f"Empty response from {url}")
        try:
            payload = response.json()
        except requests.JSONDecodeError as exc:
            raise ApiResponseError(f"Response is not valid JSON for {url}: {exc}") from exc

        ret = payload.get("ret")
        ret_text = "" if ret is None else str(ret).strip()
        errmsg = str(payload.get("errmsg", "")).strip()
        if ret_text not in ("", "0"):
            if ret_text in ("1000", "1001", "1002", "1014") or "busy" in errmsg.lower() or "login" in errmsg.lower():
                self._raise_cookie_required(f"API ret={ret_text}, errmsg={errmsg or 'unknown'}")
            raise ApiResponseError(f"API ret={ret_text}, errmsg={errmsg or 'unknown'}")
        return payload

    def _raise_cookie_required(self, reason: str) -> None:
        example = ensure_cookie_template()
        raise CookieRequiredError(
            f"{reason}. Please provide a fresh JianYing cookie via --cookie, "
            f"env JY_ONLINE_COOKIE, or config file at {example.parent / 'cookies.json'}. "
            f"Template created at {example}."
        )

    def _find_asset_type_by_route(self, route: Dict[str, Any]) -> str:
        for key, value in SEARCH_TYPES.items():
            if value == route:
                return key
        return "effect"

    def _extract_download_url(self, item: Dict[str, Any]) -> str:
        direct_candidates: List[Any] = []

        common_attr = item.get("common_attr") or {}
        if isinstance(common_attr, dict):
            item_urls = common_attr.get("item_urls") or []
            if isinstance(item_urls, list):
                direct_candidates.extend(item_urls)
            download_info = common_attr.get("download_info") or {}
            if isinstance(download_info, dict):
                direct_candidates.append(download_info.get("url"))

        direct_candidates.extend(
            [
                item.get("preview_url"),
                item.get("template_url"),
                item.get("draft_package_url"),
                item.get("video_url"),
            ]
        )

        download_info = item.get("download_info") or {}
        if isinstance(download_info, dict):
            direct_candidates.append(download_info.get("url"))

        for media_key in ("video", "image", "audio_effect", "special_effect", "filter", "sticker"):
            media = item.get(media_key) or {}
            if isinstance(media, dict):
                direct_candidates.extend(
                    [
                        media.get("url"),
                        media.get("preview_url"),
                        (media.get("origin_video") or {}).get("url"),
                        (media.get("transcoded_video") or {}).get("url"),
                        (media.get("large_image") or {}).get("image_url"),
                    ]
                )

        item_urls = item.get("item_urls") or []
        if isinstance(item_urls, list):
            direct_candidates.extend(item_urls)

        for candidate in direct_candidates:
            if isinstance(candidate, str) and candidate.startswith("http"):
                return candidate
        return ""

    def _build_filename(
        self,
        item: Dict[str, Any],
        url: str,
        response_headers: Optional[Dict[str, str]] = None,
        asset_type: str = "",
    ) -> str:
        header_name = self._filename_from_headers(response_headers or {})
        if header_name:
            stem = self._sanitize_filename_stem(Path(header_name).stem)
            suffix = Path(header_name).suffix
            if stem and suffix:
                return f"{stem}{suffix}"

        stem = self._preferred_stem(item, asset_type)
        suffix = self._infer_suffix(url, response_headers or {}, asset_type)
        return f"{stem}{suffix}"

    def build_request_headers_for_url(self, url: str) -> Dict[str, str]:
        headers: Dict[str, str] = dict(self.default_headers)
        headers.update(self.global_headers)
        lower_url = url.lower()
        if "pc/search/templates" in lower_url:
            if self.replicate_cookie_header:
                headers["Cookie"] = self.replicate_cookie_header
            if self.replicate_auth.get("x_neptune") and "X-Neptune" not in headers:
                headers["X-Neptune"] = str(self.replicate_auth["x_neptune"])
        else:
            if self.cookie_header:
                headers["Cookie"] = self.cookie_header
        return headers

    def _preferred_stem(self, item: Dict[str, Any], asset_type: str) -> str:
        common_attr = item.get("common_attr") or {}
        candidates = [
            common_attr.get("title") if isinstance(common_attr, dict) else None,
            item.get("title"),
            item.get("short_title"),
            item.get("name"),
            item.get("author"),
            item.get("id"),
            item.get("web_id"),
            common_attr.get("id") if isinstance(common_attr, dict) else None,
        ]
        for candidate in candidates:
            if candidate is None:
                continue
            text = self._sanitize_filename_stem(str(candidate))
            if text:
                return text
        fallback = asset_type or "jianying_asset"
        return self._sanitize_filename_stem(fallback) or "jianying_asset"

    def _infer_suffix(self, url: str, response_headers: Dict[str, str], asset_type: str) -> str:
        header_name = self._filename_from_headers(response_headers)
        if header_name:
            suffix = Path(header_name).suffix
            if suffix:
                return suffix.lower()

        url_suffix = self._suffix_from_url(url)
        if asset_type in {"music", "audio_effect"} and url_suffix in {".m4a", ".mp3", ".wav", ".aac", ".ogg"}:
            return url_suffix

        content_type = str(response_headers.get("Content-Type") or response_headers.get("content-type") or "")
        suffix = self._suffix_from_content_type(content_type)
        if suffix:
            return suffix

        if url_suffix:
            return url_suffix

        return self._default_suffix_for_type(asset_type)

    def _filename_from_headers(self, headers: Dict[str, str]) -> str:
        content_disposition = str(headers.get("Content-Disposition") or headers.get("content-disposition") or "").strip()
        if not content_disposition:
            return ""

        match = re.search(r"filename\*=UTF-8''([^;]+)", content_disposition, flags=re.IGNORECASE)
        if match:
            return urllib.parse.unquote(match.group(1)).strip().strip('"')

        match = re.search(r'filename="?([^";]+)"?', content_disposition, flags=re.IGNORECASE)
        if match:
            return urllib.parse.unquote(match.group(1)).strip()
        return ""

    def _suffix_from_content_type(self, content_type: str) -> str:
        normalized = content_type.split(";", 1)[0].strip().lower()
        if not normalized:
            return ""
        manual_map = {
            "audio/mp4": ".m4a",
            "audio/mpeg": ".mp3",
            "application/zip": ".zip",
            "application/json": ".json",
            "image/png": ".png",
            "image/jpeg": ".jpg",
            "image/webp": ".webp",
            "video/mp4": ".mp4",
        }
        if normalized in manual_map:
            return manual_map[normalized]
        guessed = mimetypes.guess_extension(normalized) or ""
        if guessed == ".jpe":
            return ".jpg"
        return guessed.lower()

    def _suffix_from_url(self, url: str) -> str:
        parsed = urllib.parse.urlparse(url)
        suffix = Path(parsed.path).suffix.lower()
        if suffix:
            return suffix
        query = urllib.parse.parse_qs(parsed.query)
        mime_type = (query.get("mime_type") or [""])[0]
        return self._suffix_from_content_type(mime_type.replace("_", "/"))

    def _default_suffix_for_type(self, asset_type: str) -> str:
        default_map = {
            "music": ".m4a",
            "audio_effect": ".mp3",
            "sticker": ".png",
            "template": ".zip",
        }
        return default_map.get(asset_type, ".bin")

    def _sanitize_filename_stem(self, value: str) -> str:
        cleaned = value.strip()
        cleaned = re.sub(r'[<>:"/\\|?*\r\n\t]+', "_", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned)
        cleaned = cleaned.strip(" .")
        if len(cleaned) > 120:
            cleaned = cleaned[:120].rstrip(" .")
        return cleaned

    def _allocate_target_path(self, target_dir: Path, filename: str) -> Path:
        stem = Path(filename).stem
        suffix = Path(filename).suffix
        candidate = target_dir / filename
        counter = 1
        while candidate.exists():
            candidate = target_dir / f"{stem}_{counter}{suffix}"
            counter += 1
        return candidate
