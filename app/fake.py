"""Offline extractor used by the automated tests and the clearly-labelled demo mode.

It serves locally generated sample media through the same interface as the yt-dlp adapter,
so the whole pipeline (job queue, progress, lossless merge, verification, downloads, UI)
is exercised exactly as in production. It never touches the network.
"""
from __future__ import annotations

import copy
import json
import os
import time

from .extractor import ExtractError, check_limits, pick_entry
from .formats import build_options, find_formats


class FakeExtractor:
    name = "fake"

    def __init__(self, catalog_path: str, chunk_delay: float = 0.0):
        with open(catalog_path, encoding="utf-8") as fh:
            self.catalog: dict = json.load(fh)
        self.base = os.path.dirname(os.path.abspath(catalog_path))
        self.chunk_delay = chunk_delay
        self.calls: dict[str, int] = {}

    def version(self) -> str:
        return "fake-1"

    def _lookup(self, url: str) -> dict:
        key = url.split("#")[0]
        if key not in self.catalog:
            key = key.split("?")[0] if "watch?v=" not in key else key
        if key not in self.catalog:
            raise ExtractError("unsupported")
        item = self.catalog[key]
        if item.get("error"):
            raise ExtractError(item["error"], item.get("temporary", False))
        return item

    def extract(self, url: str) -> dict:
        from .extractor import probe_file_fields
        info = copy.deepcopy(self._lookup(url)["info"])
        # mirror YtDlpExtractor.enrich_unknown_formats with the local sample files
        for e in (info.get("entries") or [info]):
            for f in e.get("formats") or []:
                blank = not f.get("width") and f.get("vcodec") is None and f.get("_unlabelled")
                # like the real extractor: also measure the sound inside files that carry picture + sound
                sound = f.get("width") and f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none") and not f.get("abr")
                if f.get("_path") and (blank or sound):
                    res = probe_file_fields(os.path.join(self.base, f["_path"]))
                    if res:
                        f.update({k: v for k, v in res.items() if v is not None and (blank or k in ("abr", "asr", "audio_channels", "audio_profile", "_probed"))})
        return info

    def download(self, url, option_id, entry_index, entry_id, workdir, progress, cancelled, limits) -> dict:
        item = self._lookup(url)
        n = self.calls[url] = self.calls.get(url, 0) + 1
        if item.get("fail_download_times", 0) >= n:
            raise ExtractError(item.get("fail_code", "access_denied"), True)
        info = copy.deepcopy(item["info"])
        if item.get("formats_on_download") is not None:
            info["formats"] = [f for f in info["formats"] if f["format_id"] in item["formats_on_download"]]
        entry = pick_entry(info, entry_index, entry_id)
        v, a = find_formats(entry, option_id)
        if v is None:
            raise ExtractError("quality_unavailable", alternatives=build_options(entry)["options"])
        check_limits(entry, [f for f in (v, a) if f], limits)
        out = {"entry": entry, "video": None, "audio": None, "video_format": v, "audio_format": a}
        for role, fmt in (("video", v), ("audio", a)):
            if fmt is None:
                continue
            src = os.path.join(self.base, fmt["_path"])
            dst = os.path.join(workdir, f"stream.{fmt['format_id']}.{fmt['ext']}")
            total = os.path.getsize(src)
            done = 0
            with open(src, "rb") as fi, open(dst + ".part", "wb") as fo:
                while True:
                    if cancelled():
                        raise ExtractError("cancelled")
                    chunk = fi.read(256 * 1024)
                    if not chunk:
                        break
                    fo.write(chunk)
                    done += len(chunk)
                    if limits.get("max_filesize") and done > limits["max_filesize"]:
                        raise ExtractError("too_large")
                    progress(role, {"status": "downloading", "downloaded_bytes": done, "total_bytes": total,
                                    "speed": 5_000_000, "eta": 1, "info_dict": fmt})
                    if self.chunk_delay:
                        time.sleep(self.chunk_delay)
            os.replace(dst + ".part", dst)
            progress(role, {"status": "finished", "downloaded_bytes": total, "total_bytes": total, "info_dict": fmt})
            out[role] = dst
        return out
