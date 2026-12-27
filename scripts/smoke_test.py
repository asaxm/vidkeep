"""Real end-to-end platform verification. Run it ON THE DEPLOYED SERVER (it needs yt-dlp and
internet access):

    python -m scripts.smoke_test                # all platforms, up to 3 links each
    python -m scripts.smoke_test youtube tiktok # selected platforms

For every platform it analyses real public links, downloads the default (highest) quality
through the production pipeline, and checks the delivered file with ffprobe (resolution,
frame rate, codecs, audio, duration, HDR) plus packet-level stream comparison. Results are
written to PLATFORM_STATUS_FILE (shown on the website) and a Markdown report next to it.

Test links come from data/test_urls.json (your own representative links: portrait, 4K,
60 fps, ...) and, as a fallback, from the test cases maintained inside yt-dlp's extractors.
A platform is only marked "verified" when every tested link downloaded and verified.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import shutil
import socket
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("VIDKEEP_NO_AUTOAPP", "1")

from app import diag, media, netguard  # noqa: E402
from app.config import Settings, settings as default_settings  # noqa: E402
from app.extractor import ExtractError  # noqa: E402
from app.formats import build_options  # noqa: E402
from app.jobs import JobManager  # noqa: E402
from app.platforms import PLATFORMS, detect_platform  # noqa: E402

PER_PLATFORM = int(os.environ.get("SMOKE_PER_PLATFORM", "3"))
MAX_MB = int(os.environ.get("SMOKE_MAX_MB", "300"))
# The server-side iPhone conversion is only a fallback (phones convert on the device). On the free host it takes
# ~40 min of CPU for a reel, so the daily check does not run it unless asked (SMOKE_CONVERT=1).
SMOKE_CONVERT = os.environ.get("SMOKE_CONVERT", "0") == "1"
SKIP_CODES = {"playlist_not_supported", "too_large", "too_long", "live_not_supported"}


def curated_urls() -> dict[str, list[str]]:
    path = os.path.join(ROOT, "data", "test_urls.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return {k: [u for u in v if isinstance(u, str) and u.startswith("http")] for k, v in data.items() if not k.startswith("_")}
    except (OSError, ValueError):
        return {}


def ytdlp_test_urls() -> dict[str, list[str]]:
    """Public test links that yt-dlp's maintainers keep inside each site extractor."""
    out: dict[str, list[str]] = {}
    try:
        from yt_dlp.extractor import gen_extractor_classes
    except ImportError:
        return out
    for ie in gen_extractor_classes():
        try:
            cases = list(ie.get_testcases(include_onlymatching=False))
        except Exception:  # noqa: BLE001
            continue
        for tc in cases:
            url = tc.get("url")
            if not url or tc.get("skip") or tc.get("only_matching") or "playlist" in tc or tc.get("playlist_mincount"):
                continue
            key = detect_platform(url)["key"]
            if key == "other":
                continue
            out.setdefault(key, [])
            if url not in out[key]:
                out[key].append(url)
    return out


def run(platform_keys: list[str] | None = None, settings: Settings | None = None, extractor=None,
        urls: dict[str, list[str]] | None = None, busy=None, convert_check: bool = False) -> dict:
    s = settings or default_settings
    netguard.install_guard()
    if extractor is None:
        from app.extractor import YtDlpExtractor
        extractor = YtDlpExtractor(s)
    work = tempfile.mkdtemp(prefix="smoke-", dir=s.data_dir if os.path.isdir(s.data_dir) else None)
    ts = Settings(data_dir=work, max_workers=1, max_filesize_mb=MAX_MB, retention_min=1, active_jobs_per_ip=99, max_queue=99)
    jobs = JobManager(ts, extractor)
    curated, fallback = (urls, {}) if urls is not None else (curated_urls(), ytdlp_test_urls())
    status_path = s.platform_status_file
    try:
        with open(status_path, encoding="utf-8") as fh:
            previous = json.load(fh).get("platforms", {})
    except (OSError, ValueError):
        previous = {}
    result_platforms = dict(previous)
    conversion = None
    started = time.time()
    for key, name, _ in PLATFORMS:
        if platform_keys and key not in platform_keys:
            continue
        if key in s.disabled_platforms:
            result_platforms.pop(key, None)
            continue
        candidates = (curated.get(key, []) + [u for u in fallback.get(key, []) if u not in curated.get(key, [])])[:PER_PLATFORM * 3]
        tests = []
        for url in candidates:
            if len(tests) >= PER_PLATFORM:
                break
            waited = 0
            while busy and busy() and waited < 1800:   # never compete with a visitor's download
                time.sleep(10)
                waited += 10
            diag.smoke_set(stage="checking", platform=key)
            rec = check_one(url, extractor, jobs)
            print(json.dumps(rec, ensure_ascii=False))
            # A test link that is a profile/playlist, or bigger than the test size cap, says nothing
            # about whether this platform's videos download: skip it and try the next link.
            if rec.get("error") in SKIP_CODES:
                continue
            tests.append(rec)
        convert_candidate = None
        if conversion is None and (SMOKE_CONVERT or convert_check):
            convert_candidate = next((t for t in tests if t.get("ok") and t.get("_convert_option")), None)
            if convert_candidate:
                convert_candidate = (convert_candidate["_url"], convert_candidate["_convert_option"], convert_candidate.get("_entry"))
        for t in tests:
            for k in ("_url", "_convert_option", "_entry"):
                t.pop(k, None)
        ok = sum(1 for t in tests if t["ok"])
        if not tests:
            status, note = "untested", "no public test link available"
        elif ok == len(tests):
            status, note = "verified", ""
        elif ok:
            status, note = "partial", "; ".join(sorted({t.get("error") or "" for t in tests if not t["ok"]}))
        elif all(t.get("error") == "unsupported" for t in tests):
            status, note = "unsupported", ""
        else:
            status, note = "unavailable", "; ".join(sorted({t.get("error") or "" for t in tests}))
        result_platforms[key] = {"name": name, "status": status, "note": note, "tests": tests,
                                 "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        _write(status_path, result_platforms, extractor, started, final=False, conversion=conversion)  # progress is visible while running
        if convert_candidate:
            # Platform results are already saved above, so a slow conversion never hides them.
            conversion = check_conversion(*convert_candidate, extractor, jobs)
            _write(status_path, result_platforms, extractor, started, final=False, conversion=conversion)
    jobs.shutdown()
    shutil.rmtree(work, ignore_errors=True)
    return _write(status_path, result_platforms, extractor, started, final=True, conversion=conversion)


def check_conversion(url: str, option_id: str, entry: tuple | None, extractor, jobs: JobManager) -> dict:
    """Real iPhone conversion on this server: time it and check what it delivered."""
    rec: dict = {"ok": False, "url_host": url.split("/")[2], "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    try:
        info = extractor.extract(url)
        e = info
        idx, eid = (entry or (None, None))
        if info.get("_type") in ("playlist", "multi_video"):
            e = next(x for x in info["entries"] if x and str(x.get("id")) == str(eid))
        opt = next(o for o in build_options(e)["options"] if o["id"] == option_id)
        t0 = time.time()
        job = jobs.submit(url=url, option_id=option_id, entry_index=idx, entry_id=eid, option=opt, title="conversion check",
                          platform=detect_platform(url), client="smoke-convert")
        diag.smoke_set(stage="iphone_conversion")
        while job.state not in ("ready", "error", "cancelled") and time.time() - t0 < 3600:
            diag.smoke_set(job_state=job.state, progress=round(job.progress or 0, 3), elapsed_s=round(time.time() - t0))
            time.sleep(5)
        rec["total_seconds"] = round(time.time() - t0, 1)
        if job.state != "ready":
            rec["error"] = job.error_code or job.state
            return rec
        v = job.report["output"]["video"]
        rec.update(ok=True, convert_seconds=job.report.get("convert_seconds"), video_seconds=job.report["output"].get("duration"),
                   width=v.get("display_width"), height=v.get("display_height"), vcodec=v.get("codec"), fps=v.get("fps"),
                   audio=[a["codec"] for a in job.report["output"]["audio"]], size=job.size)
    except Exception as exc:  # noqa: BLE001
        rec["error"] = f"{type(exc).__name__}"
    rec["memory"] = diag.memory()
    return rec


def _write(status_path: str, platforms: dict, extractor, started: float, final: bool, conversion: dict | None = None) -> dict:
    data = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "environment": f"{socket.gethostname()} · yt-dlp {extractor.version()}" + ("" if final else " · check in progress"),
        "duration_s": round(time.time() - started),
        "platforms": platforms,
    }
    if conversion is not None:
        data["iphone_conversion"] = conversion
    os.makedirs(os.path.dirname(status_path) or ".", exist_ok=True)
    tmp = status_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, status_path)
    if final:
        with open(os.path.splitext(status_path)[0] + "_report.md", "w", encoding="utf-8") as fh:
            fh.write(markdown(data))
    return data


def check_one(url: str, extractor, jobs: JobManager) -> dict:
    rec: dict = {"url_host": url.split("/")[2], "ok": False}
    try:
        info = extractor.extract(url)
        if info.get("_type") in ("playlist", "multi_video"):
            entries = [e for e in info.get("entries") or [] if e and e.get("_type") != "url"]
            if not entries:
                raise ExtractError("playlist_not_supported")
            entry, idx, eid = entries[0], 0, str(entries[0].get("id"))
        else:
            entry, idx, eid = info, None, None
        opts = build_options(entry)
        if not opts["options"]:
            raise ExtractError("no_formats")
        best = opts["options"][0]
        rec.update(option=best["id"], expected=f"{best['width']}x{best['height']}@{best['fps']}", separate_streams=best["separate_streams"])
        job = jobs.submit(url=url, option_id=best["id"], entry_index=idx, entry_id=eid, option=best,
                          title=entry.get("title") or "test", platform=detect_platform(url), client="smoke")
        deadline = time.time() + 900
        while job.state not in ("ready", "error", "cancelled") and time.time() < deadline:
            time.sleep(1)
        if job.state != "ready":
            raise ExtractError(job.error_code or "timeout", detail=job.error_detail)
        out = job.report["output"]
        v = out["video"] or {}
        conv = next((o["id"] for o in opts["options"] if o.get("converted")), None)
        if conv:
            rec.update(_url=url, _convert_option=conv, _entry=(idx, eid))
        rec.update(ok=True, width=v.get("display_width"), height=v.get("display_height"), fps=v.get("fps"),
                   vcodec=v.get("codec"), hdr=v.get("hdr"), acodec=(out["audio"][0]["codec"] if out["audio"] else None),
                   silent=job.report["silent"], container=job.container, size=job.size, duration=out.get("duration"),
                   lossless=job.report["lossless"], orientation="portrait" if (v.get("display_height") or 0) > (v.get("display_width") or 0) else "landscape")
        rec["audio_audit"] = audio_audit(entry, best, out, job.file_path)
    except ExtractError as e:
        rec["error"] = e.code
        rec["detail"] = (e.detail or "")[:200]
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"internal:{type(e).__name__}"
    return rec


def _num(x):
    try:
        n = float(x) if x not in (None, "", "none") else None
        return n if n is not None and math.isfinite(n) else None   # a silent track measures -inf, which JSON cannot carry
    except (TypeError, ValueError):
        return None


def loudness(path: str) -> dict:
    """EBU R128 integrated loudness (LUFS), loudness range and true peak of the delivered file's audio."""
    import json as _json
    import subprocess
    try:
        r = subprocess.run([media.FFMPEG, "-nostdin", "-hide_banner", "-i", path, "-vn", "-sn", "-dn",
                            "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, timeout=600)
        txt = r.stderr[r.stderr.rfind("{"):r.stderr.rfind("}") + 1]
        d = _json.loads(txt)
        return {"lufs": _num(d.get("input_i")), "true_peak_db": _num(d.get("input_tp")), "lra": _num(d.get("input_lra"))}
    except Exception as exc:  # noqa: BLE001
        return {"error": type(exc).__name__}


def audio_audit(entry: dict, option: dict, out: dict, path: str | None) -> dict:
    """What audio the platform offers vs what was delivered (no URLs): every rendition that carries sound,
    the delivered stream, and its loudness."""
    offered = []
    for f in entry.get("formats") or []:
        ac = f.get("acodec")
        if ac in (None, "none") and not (f.get("abr") or f.get("asr")):
            continue
        offered.append({"id": str(f.get("format_id")), "acodec": ac, "abr": _num(f.get("abr")), "asr": _num(f.get("asr")),
                        "ch": f.get("audio_channels"), "tbr": _num(f.get("tbr")), "video": f.get("vcodec") not in (None, "none"),
                        "h": f.get("height")})
    a = (out.get("audio") or [{}])[0]
    rec = {"offered": offered[:30], "chosen": option.get("audio_format_id") or option.get("id"),
           "delivered": {"codec": a.get("codec"), "bit_rate": a.get("bit_rate"), "sample_rate": a.get("sample_rate"),
                         "channels": a.get("channels"), "profile": a.get("profile")}}
    if path and a:
        rec["loudness"] = loudness(path)
    return rec


def markdown(data: dict) -> str:
    lines = [f"# Platform verification — {data['generated_at']}", "", f"Environment: {data['environment']}", "",
             "| Platform | Status | Passed | Example result | Notes |", "|---|---|---|---|---|"]
    for key, name, _ in PLATFORMS:
        p = data["platforms"].get(key)
        if not p:
            continue
        tests = p.get("tests", [])
        good = next((t for t in tests if t.get("ok")), None)
        ex = (f"{good['width']}×{good['height']} {good.get('fps') or ''}fps {good['vcodec']}+{good.get('acodec') or 'no audio'} "
              f"{good['container']} ({good['orientation']}, video {good['lossless']['video']})") if good else ""
        lines.append(f"| {name} | {p['status']} | {sum(1 for t in tests if t.get('ok'))}/{len(tests)} | {ex} | {p.get('note', '')} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(markdown(run(sys.argv[1:] or None)))
