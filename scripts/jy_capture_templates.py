import json
import os
import urllib.parse
from pathlib import Path
from typing import Any, Dict

from jy_online_config import CAPTURE_TEMPLATE_DIR


PACKAGED_TEMPLATE_MAP = {
    "effect": CAPTURE_TEMPLATE_DIR / "search-effect.json",
    "music": CAPTURE_TEMPLATE_DIR / "search-song.json",
    "template": CAPTURE_TEMPLATE_DIR / "search-muban.json",
}


def resolve_capture_dir() -> Path:
    candidates = [
        os.getenv("JY_CAPTURE_DIR", "").strip(),
        r"E:\sucai\crawler_project\fiddler-v2rayn-10808",
        r"C:\Users\wu\Documents\Codex\2026-05-11\fiddler-v2rayn-10808",
    ]
    for raw_path in candidates:
        if not raw_path:
            continue
        candidate = Path(raw_path)
        if candidate.exists():
            return candidate
    return Path(candidates[1])


CAPTURE_DIR = resolve_capture_dir()

LEGACY_CAPTURE_MAP = {
    "effect": CAPTURE_DIR / "search-effect.saz",
    "music": CAPTURE_DIR / "search-song.saz",
    "template": CAPTURE_DIR / "search-muban.saz",
}


def load_capture_template(kind: str) -> Dict[str, Any]:
    packaged_path = PACKAGED_TEMPLATE_MAP[kind]
    if packaged_path.exists():
        return json.loads(packaged_path.read_text(encoding="utf-8"))

    import zipfile

    saz_path = LEGACY_CAPTURE_MAP[kind]
    if not saz_path.exists():
        raise FileNotFoundError(
            f"Capture template not found for '{kind}'. "
            f"Checked packaged template {packaged_path} and legacy capture {saz_path}."
        )

    with zipfile.ZipFile(saz_path, "r") as archive:
        raw = archive.read("raw/1_c.txt").decode("utf-8", errors="replace")
    return sanitize_capture_template(parse_raw_http_request(raw))


def sanitize_capture_template(template: Dict[str, Any]) -> Dict[str, Any]:
    headers = {
        key: value
        for key, value in dict(template.get("headers") or {}).items()
        if key.lower() not in {"host", "connection", "content-length", "cookie"}
    }

    # Keep structural request template data, but drop volatile auth headers.
    for key in (
        "sign",
        "x-ss-stub",
        "x-tt-trace-id",
        "x-helios",
        "x-medusa",
        "x-neptune",
        "device-time",
    ):
        headers.pop(key, None)
        headers.pop(key.title(), None)
        headers.pop(key.upper(), None)

    return {
        "method": str(template.get("method") or "POST"),
        "url": str(template.get("url") or ""),
        "query": dict(template.get("query") or {}),
        "headers": headers,
        "body": dict(template.get("body") or {}),
    }


def parse_raw_http_request(raw: str) -> Dict[str, Any]:
    parts = raw.split("\r\n\r\n", 1)
    if len(parts) == 1:
        parts = raw.split("\n\n", 1)
    head = parts[0]
    body = parts[1] if len(parts) > 1 else ""

    lines = [line.rstrip("\r") for line in head.splitlines() if line.strip()]
    request_line = lines[0]
    method, url, _ = request_line.split(" ", 2)

    parsed = urllib.parse.urlparse(url)
    query = dict(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True))

    headers: Dict[str, str] = {}
    for line in lines[1:]:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        headers[key.strip()] = value.strip()

    json_body = {}
    stripped_body = body.strip()
    if stripped_body:
        json_body = json.loads(stripped_body)

    return {
        "method": method,
        "url": f"{parsed.scheme}://{parsed.netloc}{parsed.path}",
        "query": query,
        "headers": headers,
        "body": json_body,
    }
