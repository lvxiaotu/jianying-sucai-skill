import json
import os
from pathlib import Path
from typing import Any, Dict


SKILL_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = SKILL_ROOT / "config"
DOWNLOAD_DIR = SKILL_ROOT / "downloads"
CAPTURE_TEMPLATE_DIR = SKILL_ROOT / "captures"
CANDIDATE_POOL_DIR = SKILL_ROOT / "candidate_pools"
COVER_CACHE_DIR = SKILL_ROOT / "cover_cache"
COOKIE_CONFIG_PATH = CONFIG_DIR / "cookies.json"
COOKIE_EXAMPLE_PATH = CONFIG_DIR / "cookies.example.json"

COOKIE_ATTR_KEYS = {
    "secure",
    "httponly",
    "path",
    "domain",
    "expires",
    "max-age",
    "samesite",
    "priority",
    "partitioned",
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "verify_ssl": True,
    "download_layout": "by_type",
    "default_query": {
        "effect_sdk_version": "21.2.0",
        "channel": "jianyingpro_0",
        "aid": "3704",
        "version_name": "10.5.0",
        "language": "zh-Hans",
        "region": "CN",
        "device_platform": "windows",
        "biz_id": "2",
        "version_code_num": "656640",
        "device_type": "x86_64",
        "device_id": "7012563561417",
    },
    "default_headers": {
        "Content-Type": "application/json",
        "charset": "utf-8",
        "appvr": "10.5.0",
        "lan": "zh-Hans",
        "loc": "CN",
        "pf": "4",
        "sign-ver": "1",
        "tdid": "7012563561417",
        "X-SS-DP": "3704",
        "User-Agent": "Cronet/TTNetVersion:fc5bce71 2024-12-31 QuicVersion:55af8b7a 2024-11-18",
        "Accept-Encoding": "gzip, deflate",
    },
    "auth": {
        "cookie": "",
        "sign": "",
        "x_ss_stub": "",
        "x_tt_trace_id": "",
        "x_helios": "",
        "x_medusa": "",
        "business_sign_version": "v2",
    },
    "replicate_auth": {
        "app_sdk_version": "167.0.0",
        "appid": "3704",
        "appvr": "10.5.0",
        "channel_header": "jianyingpro_0",
        "lan": "zh-hans",
        "loc": "cn",
        "pf": "4",
        "sign_ver": "1",
        "tdid": "7012563561417",
        "x_ss_dp": "3704",
        "user_agent": "Cronet/TTNetVersion:fc5bce71 2024-12-31 QuicVersion:55af8b7a 2024-11-18",
        "accept_encoding": "gzip, deflate",
        "x_neptune": "",
        "cookie": "",
        "device_time_by_endpoint": {},
        "x_tt_trace_id_by_endpoint": {},
        "sign_by_endpoint": {},
    },
    "headers": {},
}


def ensure_runtime_dirs() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    CAPTURE_TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    CANDIDATE_POOL_DIR.mkdir(parents=True, exist_ok=True)
    COVER_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def ensure_cookie_template() -> Path:
    ensure_runtime_dirs()
    if not COOKIE_EXAMPLE_PATH.exists():
        COOKIE_EXAMPLE_PATH.write_text(
            json.dumps(DEFAULT_SETTINGS, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return COOKIE_EXAMPLE_PATH


def normalize_cookie_header(raw_cookie: str) -> str:
    raw_cookie = (raw_cookie or "").strip()
    if not raw_cookie:
        return ""

    if raw_cookie.lower().startswith("cookie:"):
        raw_cookie = raw_cookie.split(":", 1)[1].strip()

    parts = [part.strip() for part in raw_cookie.split(";") if part.strip()]
    pairs = []
    seen = set()

    for part in parts:
        if "=" not in part:
            if part.lower() in COOKIE_ATTR_KEYS:
                continue
            continue

        key, value = part.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if key.lower() in COOKIE_ATTR_KEYS:
            continue

        normalized = f"{key}={value}"
        if key not in seen:
            seen.add(key)
            pairs.append(normalized)

    return "; ".join(pairs)


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _normalize_auth_block(block: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(block)
    normalized["cookie"] = normalize_cookie_header(str(normalized.get("cookie", "")))
    return normalized


def load_cookie_config(cli_cookie: str = "", cli_config_path: str = "") -> Dict[str, Any]:
    ensure_runtime_dirs()
    ensure_cookie_template()

    config_path = Path(cli_config_path) if cli_config_path else COOKIE_CONFIG_PATH
    data: Dict[str, Any] = json.loads(json.dumps(DEFAULT_SETTINGS))

    if config_path.exists():
        loaded = json.loads(config_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = _deep_merge(data, loaded)

    env_cookie = os.getenv("JY_ONLINE_COOKIE", "").strip()
    env_replicate_cookie = os.getenv("JY_ONLINE_REPLICATE_COOKIE", "").strip()

    if env_cookie:
        data["auth"]["cookie"] = env_cookie
    if env_replicate_cookie:
        data["replicate_auth"]["cookie"] = env_replicate_cookie

    if cli_cookie.strip():
        data["auth"]["cookie"] = cli_cookie.strip()
        if not data["replicate_auth"].get("cookie"):
            data["replicate_auth"]["cookie"] = cli_cookie.strip()

    if "cookie" in data and str(data.get("cookie", "")).strip():
        inline_cookie = str(data.get("cookie", "")).strip()
        if not data["auth"].get("cookie"):
            data["auth"]["cookie"] = inline_cookie
        if not data["replicate_auth"].get("cookie"):
            data["replicate_auth"]["cookie"] = inline_cookie

    data["auth"] = _normalize_auth_block(data.get("auth", {}))
    data["replicate_auth"] = _normalize_auth_block(data.get("replicate_auth", {}))
    if not data["auth"].get("cookie") and data["replicate_auth"].get("cookie"):
        data["auth"]["cookie"] = data["replicate_auth"]["cookie"]
    if not data["replicate_auth"].get("cookie") and data["auth"].get("cookie"):
        data["replicate_auth"]["cookie"] = data["auth"]["cookie"]

    if not isinstance(data.get("headers"), dict):
        data["headers"] = {}
    if not isinstance(data.get("default_headers"), dict):
        data["default_headers"] = {}
    if not isinstance(data.get("default_query"), dict):
        data["default_query"] = {}

    verify_ssl = data.get("verify_ssl", True)
    if isinstance(verify_ssl, str):
        verify_ssl = verify_ssl.strip().lower() not in {"0", "false", "no", "off"}
    data["verify_ssl"] = bool(verify_ssl)
    return data


def get_download_dir_for_type(asset_type: str) -> Path:
    ensure_runtime_dirs()
    safe_type = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (asset_type or "misc"))
    target = DOWNLOAD_DIR / safe_type
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_candidate_pool_dir() -> Path:
    ensure_runtime_dirs()
    return CANDIDATE_POOL_DIR


def get_cover_cache_dir() -> Path:
    ensure_runtime_dirs()
    return COVER_CACHE_DIR
