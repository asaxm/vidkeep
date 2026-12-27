"""Copies the live site's public health and verification results into the repo (run by .github/workflows/live-report.yml).

The free host stops an idle instance after about 15 minutes, and everything it wrote is lost. The daily platform check
starts 5 minutes after a start and needs longer than that, so without visitors it never finished. When the last saved
complete check is older than MAX_AGE_H, this script therefore keeps asking for the health page (each request keeps the
instance awake) until the check is done, and saves a complete result as data/platform_status.json, the table the site
shows after a restart. Standard library only.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(ROOT, "data", "live_report.json")
STATUS = os.path.join(ROOT, "data", "platform_status.json")
ASSETS = ("/static/convert.js", "/static/vendor/mediabunny/mediabunny.min.mjs")
MAX_AGE_H = 20          # four reports a day, one full check a day
WAIT_S = 45 * 60
POLL_S = 60
SAVED = "last committed live result, shown until the next live check finishes"


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def get(site: str, path: str) -> dict:
    try:
        with urllib.request.urlopen(site + path, timeout=90) as r:
            return json.load(r)
    except Exception as e:  # noqa: BLE001
        return {"error": repr(e)}


def head(site: str, path: str) -> dict:
    try:
        req = urllib.request.Request(site + path, method="HEAD")
        with urllib.request.urlopen(req, timeout=90) as r:
            return {"status": r.status, "type": r.headers.get("content-type"), "bytes": r.headers.get("content-length")}
    except Exception as e:  # noqa: BLE001
        return {"error": repr(e)}


def index_assets(site: str):
    try:
        with urllib.request.urlopen(site + "/", timeout=90) as r:
            return re.findall(r"/static/[\w./-]+\?v=[0-9a-f]+", r.read().decode("utf-8", "replace"))
    except Exception as e:  # noqa: BLE001
        return repr(e)


def check_due(path: str = STATUS) -> bool:
    try:
        with open(path, encoding="utf-8") as fh:
            last = dt.datetime.fromisoformat(json.load(fh)["generated_at"])
        return now() - last > dt.timedelta(hours=MAX_AGE_H)
    except (OSError, ValueError, KeyError, TypeError):
        return True


def wait_for_check(site: str, fetch=get, sleep=time.sleep, clock=time.monotonic) -> str:
    """Keeps the instance awake until its platform check has ended. Returns the last stage seen."""
    end, stage = clock() + WAIT_S, "unknown"
    while True:
        smoke = ((fetch(site, "/api/health").get("diag") or {}).get("smoke")) or {}
        stage = smoke.get("stage") or "unknown"
        print(now().isoformat(timespec="seconds"), stage, smoke.get("platform") or "", flush=True)
        if stage in ("done", "failed") or clock() >= end:
            return stage
        sleep(POLL_S)


def saved_status(live: dict) -> dict | None:
    """The committed form of a complete live check. None for a running check or the already committed table."""
    env = live.get("environment") or ""
    if not live.get("generated_at") or not live.get("platforms") or "check in progress" in env or SAVED in env:
        return None
    version = next((p for p in env.split(" · ") if p.startswith("yt-dlp ")), "yt-dlp")
    keep = ("name", "status", "passed", "total", "note", "checked_at")
    return {"generated_at": live["generated_at"], "environment": f"Render free (Frankfurt) · {version} · {SAVED}",
            "platforms": {p["key"]: {k: p.get(k) for k in keep} for p in live["platforms"]}}


def dump(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)


def main(site: str) -> int:
    due = check_due()
    stage = wait_for_check(site) if due else "not due"
    live = get(site, "/api/platforms")
    dump(REPORT, {"fetched_at": now().strftime("%Y-%m-%dT%H:%M:%SZ"), "daily_check": stage, "health": get(site, "/api/health"),
                  "platforms": live, "assets": {p: head(site, p) for p in ASSETS}, "index_assets": index_assets(site)})
    status = saved_status(live) if stage == "done" else None
    if status:
        dump(STATUS, status)
    print("daily check:", stage, "| saved:", bool(status))
    return 1 if due and not status else 0   # the report is committed either way; the run then shows as failed


if __name__ == "__main__":
    sys.exit(main(sys.argv[1].rstrip("/")))
