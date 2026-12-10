"""Operational diagnostics exposed through /api/health (no URLs, no tokens).

The free host gives no log access to the automated checks, so the server reports what an operator
needs to tell "still working" from "crashed and restarted": when this process started, what the
daily platform check is doing right now, and the container's memory use and OOM-kill count.
"""
from __future__ import annotations

import datetime as dt
import threading
import time

BOOT_TS = time.time()
BOOT_AT = dt.datetime.fromtimestamp(BOOT_TS, dt.timezone.utc).isoformat(timespec="seconds")

_lock = threading.Lock()
_smoke: dict = {"stage": "waiting"}


def smoke_set(**fields) -> None:
    with _lock:
        if "stage" in fields:
            _smoke.clear()
            _smoke["since"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        _smoke.update({k: v for k, v in fields.items() if v is not None})


def smoke_state() -> dict:
    with _lock:
        return dict(_smoke)


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="ascii") as fh:
            return fh.read().strip()
    except OSError:
        return None


def memory() -> dict:
    """Container memory (cgroup v2, falls back to v1), in MB, plus kernel OOM-kill events."""
    out: dict = {}
    for key, paths in (("current_mb", ("/sys/fs/cgroup/memory.current", "/sys/fs/cgroup/memory/memory.usage_in_bytes")),
                       ("peak_mb", ("/sys/fs/cgroup/memory.peak", "/sys/fs/cgroup/memory/memory.max_usage_in_bytes")),
                       ("limit_mb", ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"))):
        for p in paths:
            v = _read(p)
            if v and v.isdigit():
                out[key] = round(int(v) / 1048576)
                break
    events = _read("/sys/fs/cgroup/memory.events")
    if events:
        for line in events.splitlines():
            k, _, v = line.partition(" ")
            if k in ("oom", "oom_kill") and v.isdigit():
                out[k] = int(v)
    rss = _read("/proc/self/status")
    if rss:
        for line in rss.splitlines():
            if line.startswith("VmRSS:"):
                out["server_rss_mb"] = round(int(line.split()[1]) / 1024)
    return out


def snapshot() -> dict:
    return {"boot_at": BOOT_AT, "uptime_s": round(time.time() - BOOT_TS), "smoke": smoke_state(), "memory": memory()}
