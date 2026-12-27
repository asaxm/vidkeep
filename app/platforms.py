"""Platform detection and the verified-support registry.

Support status is never derived from the extractor's site list. It comes only from
``data/platform_status.json``, which is written by ``scripts/smoke_test.py`` after real
end-to-end downloads on the server.
"""
from __future__ import annotations

import json
import os
import threading
import urllib.parse

# key, display name, host suffixes
PLATFORMS: list[tuple[str, str, tuple[str, ...]]] = [
    ("youtube", "YouTube", ("youtube.com", "youtu.be", "youtube-nocookie.com")),
    ("instagram", "Instagram", ("instagram.com", "instagr.am")),
    ("tiktok", "TikTok", ("tiktok.com",)),
    ("facebook", "Facebook", ("facebook.com", "fb.watch", "fb.com")),
    ("x", "X / Twitter", ("x.com", "twitter.com", "t.co")),
    ("reddit", "Reddit", ("reddit.com", "redd.it")),
    ("pinterest", "Pinterest", ("pinterest.com", "pin.it", "pinterest.co.uk", "pinterest.ca", "pinterest.fr", "pinterest.de")),
    ("threads", "Threads", ("threads.net", "threads.com")),
    ("snapchat", "Snapchat", ("snapchat.com",)),
    ("vimeo", "Vimeo", ("vimeo.com",)),
    ("dailymotion", "Dailymotion", ("dailymotion.com", "dai.ly")),
    ("twitch", "Twitch", ("twitch.tv",)),
    ("linkedin", "LinkedIn", ("linkedin.com",)),
    ("bilibili", "Bilibili", ("bilibili.com", "b23.tv")),
    ("streamable", "Streamable", ("streamable.com",)),
    ("tumblr", "Tumblr", ("tumblr.com",)),
    ("bluesky", "Bluesky", ("bsky.app",)),
]

STATUSES = ("verified", "partial", "unavailable", "unsupported", "untested")


def detect_platform(url: str) -> dict:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    for key, name, suffixes in PLATFORMS:
        if any(host == s or host.endswith("." + s) for s in suffixes):
            return {"key": key, "name": name}
    return {"key": "other", "name": host or "Other"}


def platform_from_extractor(extractor_key: str | None, fallback: dict) -> dict:
    if not extractor_key:
        return fallback
    ek = extractor_key.lower()
    for key, name, _ in PLATFORMS:
        if ek.startswith(key) or (key == "x" and ek.startswith("twitter")):
            return {"key": key, "name": name}
    if fallback["key"] != "other":
        return fallback
    return {"key": "other", "name": extractor_key}


BUNDLED_STATUS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "platform_status.json")


class StatusRegistry:
    """Reads the live verification results. On hosts with temporary disks (Render free) the live
    file disappears on every restart; until the next check finishes, the last results committed
    to the repository (data/platform_status.json, dated) are shown instead of resetting to 'untested'."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._cache: tuple[str, float, dict] | None = None

    def load(self) -> dict:
        with self._lock:
            path = self.path if os.path.exists(self.path) else BUNDLED_STATUS
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                return self._default()
            if self._cache and self._cache[0] == path and self._cache[1] == mtime:
                return self._cache[2]
            try:
                with open(path, encoding="utf-8") as fh:
                    data = json.load(fh, parse_constant=lambda _: None)   # NaN and Infinity would make the results page fail
            except (OSError, ValueError):
                return self._default()
            self._cache = (path, mtime, data)
            return data

    def _default(self) -> dict:
        return {
            "generated_at": None,
            "environment": None,
            "platforms": {k: {"name": n, "status": "untested", "tests": []} for k, n, _ in PLATFORMS},
        }

    def summary(self) -> list[dict]:
        data = self.load()
        plats = data.get("platforms", {})
        out = []
        for key, name, _ in PLATFORMS:
            p = plats.get(key, {})
            status = p.get("status", "untested")
            if status not in STATUSES:
                status = "untested"
            out.append({
                "key": key,
                "name": name,
                "status": status,
                "passed": p.get("passed", sum(1 for t in p.get("tests", []) if t.get("ok"))),
                "total": p.get("total", len(p.get("tests", []))),
                "note": p.get("note", ""),
                "checked_at": p.get("checked_at") or data.get("generated_at"),
            })
        return out

    def status_of(self, key: str) -> str:
        for p in self.summary():
            if p["key"] == key:
                return p["status"]
        return "untested"
