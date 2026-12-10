"""Background download jobs: bounded worker pool, isolated per-job storage, lossless
assembly, verification and automatic deletion."""
from __future__ import annotations

import logging
import os
import re
import secrets
import shutil
import threading
import time
import unicodedata
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import media
from .extractor import ExtractError, redact
from .formats import MIME, choose_container

log = logging.getLogger("vidkeep.jobs")

ACTIVE_STATES = {"queued", "preparing", "downloading", "retrying", "merging", "converting", "verifying"}
FINAL_STATES = {"ready", "error", "cancelled", "expired"}
RETRYABLE = {"access_denied", "network", "download_failed", "rate_limited"}


@dataclass
class Job:
    id: str
    token: str
    url: str
    option_id: str
    entry_index: int | None
    entry_id: str | None
    option: dict
    title: str
    platform: dict
    client: str
    dir: str
    state: str = "queued"
    progress: float = 0.0
    downloaded: int = 0
    total: int | None = None
    speed: float | None = None
    eta: float | None = None
    error_code: str | None = None
    error_temporary: bool = False
    error_detail: str = ""
    alternatives: list = field(default_factory=list)
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    started: float | None = None
    finished: float | None = None
    file_path: str | None = None
    filename: str | None = None
    container: str | None = None
    content_type: str | None = None
    size: int | None = None
    report: dict = field(default_factory=dict)
    attempts: int = 0
    cancel_event: threading.Event = field(default_factory=threading.Event)
    _roles: dict = field(default_factory=dict)

    def public(self, queue_position: int | None = None) -> dict:
        d = {
            "id": self.id,
            "state": self.state,
            "progress": round(self.progress, 4),
            "downloaded": self.downloaded,
            "total": self.total,
            "speed": self.speed,
            "eta": self.eta,
            "title": self.title,
            "platform": self.platform,
            "option": self.option,
            "created": self.created,
            "finished": self.finished,
            "attempts": self.attempts,
        }
        if queue_position is not None:
            d["queue_position"] = queue_position
        if self.state == "error":
            d["error"] = {"code": self.error_code, "temporary": self.error_temporary, "alternatives": self.alternatives,
                          "detail": self.error_detail[:300]}  # extractor message, URLs already removed
        if self.state == "ready":
            d["file"] = {"filename": self.filename, "size": self.size, "container": self.container, "content_type": self.content_type}
            d["report"] = self.report
        return d


def safe_filename(title: str, label: str | None, ext: str) -> str:
    t = unicodedata.normalize("NFC", title or "video")
    t = "".join(ch for ch in t if unicodedata.category(ch)[0] != "C")
    t = re.sub(r'[\\/:*?"<>|#%&{}$!`=@+]', " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .-_") or "video"
    t = t[:100].rstrip(" .-_")
    q = ""
    if label:
        q = " (" + re.sub(r"[^0-9A-Za-z ]", "", label.split("·")[0]).strip() + ")"
    return f"{t}{q}.{ext}"


class JobManager:
    def __init__(self, settings, extractor):
        self.s = settings
        self.extractor = extractor
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=max(1, settings.max_workers), thread_name_prefix="job")
        self.convert_lock = threading.Semaphore(1)  # conversions are CPU-heavy: one at a time
        self._stop = threading.Event()
        os.makedirs(self.s.jobs_dir, exist_ok=True)
        os.chmod(self.s.jobs_dir, 0o700)
        self._wipe_orphans()
        self._janitor = threading.Thread(target=self._janitor_loop, name="janitor", daemon=True)
        self._janitor.start()

    # ------------------------------------------------------------------ lifecycle
    def _wipe_orphans(self) -> None:
        """Job state lives in memory; anything on disk at startup belongs to a previous process."""
        for name in os.listdir(self.s.jobs_dir):
            shutil.rmtree(os.path.join(self.s.jobs_dir, name), ignore_errors=True)

    def shutdown(self) -> None:
        self._stop.set()
        for j in list(self.jobs.values()):
            j.cancel_event.set()
        self.pool.shutdown(wait=False, cancel_futures=True)

    def _janitor_loop(self) -> None:
        while not self._stop.wait(15):
            try:
                self.sweep()
            except Exception:  # noqa: BLE001
                log.exception("janitor failure")

    def sweep(self, now: float | None = None) -> None:
        now = now or time.time()
        retention = self.s.retention_min * 60
        with self.lock:
            jobs = list(self.jobs.values())
        for j in jobs:
            if j.state in ACTIVE_STATES and now - j.created > self.s.job_timeout_s + 60:
                j.cancel_event.set()
                self._fail(j, "timeout", True)
            if j.state in FINAL_STATES - {"expired"} and j.finished and now - j.finished > retention:
                shutil.rmtree(j.dir, ignore_errors=True)
                j.state, j.file_path, j.report = "expired", None, {}
                j.updated = now
            if j.state == "expired" and now - (j.finished or now) > retention + 24 * 3600:
                with self.lock:
                    self.jobs.pop(j.id, None)

    # ------------------------------------------------------------------ API
    def busy(self) -> bool:
        with self.lock:
            return any(j.state in ACTIVE_STATES for j in self.jobs.values())

    def counts(self) -> dict:
        with self.lock:
            states = [j.state for j in self.jobs.values()]
        return {s: states.count(s) for s in set(states)}

    def queue_position(self, job: Job) -> int | None:
        if job.state != "queued":
            return None
        with self.lock:
            return sum(1 for j in self.jobs.values() if j.state == "queued" and j.created < job.created) + 1

    def submit(self, *, url, option_id, entry_index, entry_id, option, title, platform, client) -> Job:
        with self.lock:
            queued = sum(1 for j in self.jobs.values() if j.state == "queued")
            mine = sum(1 for j in self.jobs.values() if j.client == client and j.state in ACTIVE_STATES)
            if queued >= self.s.max_queue:
                raise ExtractError("server_busy", True)
            if mine >= self.s.active_jobs_per_ip:
                raise ExtractError("too_many_active", True)
            free = shutil.disk_usage(self.s.data_dir).free
            need = (option.get("filesize") or 0) * 2.2 + 512 * 1024 * 1024
            if free < need:
                raise ExtractError("server_busy", True)
            jid = uuid.uuid4().hex
            d = os.path.join(self.s.jobs_dir, jid)
            os.makedirs(d, mode=0o700)
            job = Job(id=jid, token=secrets.token_urlsafe(24), url=url, option_id=option_id, entry_index=entry_index,
                      entry_id=entry_id, option=option, title=title, platform=platform, client=client, dir=d)
            self.jobs[jid] = job
        self.pool.submit(self._run, job)
        log.info("job %s queued platform=%s option=%s", jid, platform.get("key"), option_id)
        return job

    def get(self, jid: str, token: str) -> Job | None:
        job = self.jobs.get(jid)
        if not job or not token or not secrets.compare_digest(job.token, token):
            return None
        return job

    def cancel(self, job: Job) -> None:
        job.cancel_event.set()
        if job.state in ACTIVE_STATES:
            self._fail(job, "cancelled", False, state="cancelled")

    # ------------------------------------------------------------------ worker
    def _set(self, job: Job, **kw) -> None:
        for k, v in kw.items():
            setattr(job, k, v)
        job.updated = time.time()

    def _fail(self, job: Job, code: str, temporary: bool = False, detail: str = "", alternatives=None, state="error") -> None:
        if job.state in FINAL_STATES:
            return
        self._set(job, state=state, error_code=code, error_temporary=temporary, error_detail=redact(detail),
                  alternatives=alternatives or [], finished=time.time(), file_path=None)
        for name in os.listdir(job.dir) if os.path.isdir(job.dir) else []:
            try:
                os.remove(os.path.join(job.dir, name))
            except OSError:
                pass
        log.info("job %s %s code=%s detail=%s", job.id, state, code, job.error_detail[:300])

    def _progress(self, job: Job, role: str, d: dict) -> None:
        r = job._roles.setdefault(role, {"done": 0, "total": None})
        r["done"] = d.get("downloaded_bytes") or r["done"]
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if not total and d.get("fragment_count") and d.get("fragment_index"):
            frac = d["fragment_index"] / d["fragment_count"]
            total = int(r["done"] / frac) if frac > 0 else None
        if total:
            r["total"] = total
        if d.get("status") == "finished":
            r["total"] = r["done"] = d.get("total_bytes") or d.get("downloaded_bytes") or r["done"]
        roles = list(job._roles.values())
        expected_roles = 2 if job.option.get("audio_format_id") else 1
        done = sum(x["done"] for x in roles)
        totals = [x["total"] for x in roles if x["total"]]
        total_all = sum(totals) if len(totals) == len(roles) else None
        if total_all and len(roles) == expected_roles:
            frac = min(done / total_all, 1.0)
        elif total_all:
            frac = min(done / total_all, 1.0) * (len(roles) / expected_roles)
        else:
            frac = 0.0
        share = 0.45 if job.option.get("converted") else 0.9   # conversions spend the rest converting
        self._set(job, state="downloading", downloaded=done, total=total_all, speed=d.get("speed"),
                  eta=d.get("eta"), progress=max(job.progress, min(share, frac * share)))

    def _run(self, job: Job) -> None:
        if job.cancel_event.is_set() or job.state in FINAL_STATES:
            return
        self._set(job, state="preparing", started=time.time())
        deadline = job.created + self.s.job_timeout_s
        limits = {"max_duration_s": self.s.max_duration_s, "max_filesize": self.s.max_filesize}

        def cancelled() -> bool:
            if time.time() > deadline:
                job.cancel_event.set()
                job.report["timed_out"] = True
            return job.cancel_event.is_set()

        try:
            result = None
            for attempt in (1, 2, 3):
                job.attempts = attempt
                job._roles = {}
                try:
                    result = self.extractor.download(job.url, job.option_id, job.entry_index, job.entry_id, job.dir,
                                                     lambda role, d: self._progress(job, role, d), cancelled, limits)
                    break
                except ExtractError as e:
                    if e.code == "cancelled" or cancelled():
                        raise
                    if e.code in RETRYABLE and attempt < 3:
                        # Bounded retry with fresh extraction (expired / throttled media URLs).
                        self._set(job, state="retrying", progress=0.0)
                        for name in os.listdir(job.dir):
                            os.remove(os.path.join(job.dir, name))
                        if job.cancel_event.wait(3 * attempt):
                            raise ExtractError("cancelled") from e
                        continue
                    raise
            assert result is not None
            self._assemble(job, result)
        except ExtractError as e:
            if job.report.get("timed_out"):
                self._fail(job, "timeout", True)
            elif e.code == "cancelled":
                self._fail(job, "cancelled", state="cancelled")
            else:
                self._fail(job, e.code, e.temporary, e.detail, e.alternatives)
        except media.MediaError as e:
            self._fail(job, str(e), False)
        except Exception as e:  # noqa: BLE001
            log.error("job %s internal error: %s", job.id, redact(repr(e)))
            self._fail(job, "internal_error", True)

    def _assemble(self, job: Job, result: dict) -> None:
        if job.cancel_event.is_set():
            raise ExtractError("cancelled")
        self._set(job, state="merging", progress=0.45 if job.option.get("converted") else 0.92)
        vpath, apath = result["video"], result.get("audio")
        timeout = max(120, self.s.job_timeout_s // 2)
        vsum = media.summarize(media.probe(vpath))
        asum = media.summarize(media.probe(apath)) if apath else None
        if not vsum.get("video"):
            raise media.MediaError("no_video_stream")
        vfam = media.vfam_of(vsum)
        afam = media.afam_of(asum) if asum else media.afam_of(vsum)
        container = choose_container(vfam, afam, os.path.splitext(vpath)[1][1:], os.path.splitext(apath)[1][1:] if apath else None)
        converting = bool(job.option.get("converted"))
        if converting:
            return self._convert(job, result, vpath, apath, vsum, asum)
        out = os.path.join(job.dir, f"output.{container}")
        command = None
        if not apath and media.format_matches_container(vsum, container) and not (
                container == "mp4" and vfam == "hevc" and (vsum["video"].get("codec_tag") == "hev1")):
            # Single complete file already in the right container: deliver the platform's bytes untouched.
            os.replace(vpath, out)
            untouched = True
        else:
            trim = bool(apath and asum and asum.get("video"))
            command = media.remux(vpath, apath, out, container, vfam, vsum["video"].get("codec_tag"), timeout, trim_to_video=trim)
            untouched = False
        if job.cancel_event.is_set():
            raise ExtractError("cancelled")
        self._set(job, state="verifying", progress=0.96)
        osum = media.summarize(media.probe(out))
        entry = result.get("entry") or {}
        issues = media.verify(osum, job.option, vsum, asum, entry.get("duration"))
        if untouched:
            lossless = {"video": "original_file", "audio": "original_file" if osum.get("audio") else None}
        else:
            lossless = {
                "video": media.compare_streams(vpath, vsum, out, "v"),
                "audio": ((media.compare_prefix(apath, out, "a") if asum and asum.get("video") else media.compare_streams(apath, asum, out, "a")) if apath else
                          (media.compare_streams(vpath, vsum, out, "a") if vsum.get("audio") else None)),
            }
            if "different" in lossless.values():
                issues.append("stream_data_changed")
        if not osum.get("audio"):
            from .formats import has_audio, is_audio_only, usable
            fmts = (result.get("entry") or {}).get("formats") or []
            if any(usable(f) and (is_audio_only(f) or has_audio(f) is True) for f in fmts):
                issues.append("audio_available_but_not_included")
        if issues:
            raise ExtractError("verification_failed", False, ",".join(issues))
        for p in (vpath, apath):
            if p and os.path.exists(p) and p != out:
                os.remove(p)
        silent = not osum.get("audio")
        notes = []
        ow, oh = (osum["video"] or {}).get("display_width"), (osum["video"] or {}).get("display_height")
        w, h = job.option.get("width"), job.option.get("height")
        if w and h and ow and {ow, oh} != {w, h}:
            notes.append(f"platform listed this rendition as {w}x{h}; the file it actually served is {ow}x{oh} (delivered unchanged)")
        # Name the file after what was actually delivered (measured), not the platform's listing.
        from .formats import quality_label
        label = quality_label(ow, oh) if ow and oh else job.option.get("label")
        filename = safe_filename(job.title, label, container)
        size = os.path.getsize(out)
        report = {
            "output": osum,
            "source_video": vsum,
            "source_audio": asum,
            "silent": silent,
            "lossless": lossless,
            "processing": "original file delivered unchanged" if untouched else "stream copy (remux) - no re-encoding",
            "ffmpeg_args": [a if not a.startswith("/") else os.path.basename(a) for a in command] if command else None,
            "container_note": None if container == "mp4" else container,
            "source_format_ids": {"video": job.option.get("video_format_id"), "audio": job.option.get("audio_format_id")},
            "verified": True,
            "notes": notes,
        }
        self._set(job, state="ready", progress=1.0, file_path=out, filename=filename, container=container,
                  content_type=MIME.get(container, "application/octet-stream"), size=size, report=report,
                  finished=time.time(), speed=None, eta=None)
        log.info("job %s ready container=%s size=%s", job.id, container, size)

    def _convert(self, job: Job, result: dict, vpath: str, apath: str | None, vsum: dict, asum: dict | None) -> None:
        """Opt-in iPhone version: H.264 at visually transparent quality; audio copied when it is AAC."""
        from .formats import quality_label
        if vsum["video"].get("hdr"):
            raise ExtractError("convert_hdr_unsupported")
        afam = media.afam_of(asum) if asum else media.afam_of(vsum)
        out = os.path.join(job.dir, "output.mp4")
        duration = vsum.get("duration") or (result.get("entry") or {}).get("duration")
        self._set(job, state="converting", progress=0.45, speed=None, eta=None)
        start = time.time()

        def prog(frac: float, rate: float | None) -> None:
            eta = ((1 - frac) / rate) if rate else None
            self._set(job, state="converting", progress=0.45 + 0.5 * frac, eta=eta)

        with self.convert_lock:
            if job.cancel_event.is_set():
                raise ExtractError("cancelled")
            cmd = media.transcode(vpath, apath, out, afam == "aac", duration, prog, job.cancel_event.is_set,
                                  max(300, self.s.job_timeout_s - int(time.time() - job.created)))
        self._set(job, state="verifying", progress=0.96)
        osum = media.summarize(media.probe(out))
        ov, sv = osum.get("video") or {}, vsum["video"]
        issues = []
        if (ov.get("width"), ov.get("height")) != (sv["width"], sv["height"]):
            issues.append("resolution_changed")
        if sv.get("fps") and ov.get("fps") and abs(sv["fps"] - ov["fps"]) > sv["fps"] * 0.02:
            issues.append("frame_rate_changed")
        if ov.get("codec") != "h264":
            issues.append("not_h264")
        if (asum and asum.get("audio") or vsum.get("audio")) and not osum.get("audio"):
            issues.append("audio_missing")
        if duration and osum.get("duration") and abs(osum["duration"] - duration) > max(3.0, duration * 0.03):
            issues.append("duration_mismatch")
        if issues:
            raise ExtractError("verification_failed", False, ",".join(issues))
        for p in (vpath, apath):
            if p and os.path.exists(p):
                os.remove(p)
        ow, oh = ov.get("display_width"), ov.get("display_height")
        label = (quality_label(ow, oh) if ow and oh else job.option.get("label") or "").split("·")[0].strip()
        filename = safe_filename(job.title, f"{label} iPhone", "mp4")
        report = {
            "output": osum, "source_video": vsum, "source_audio": asum, "silent": not osum.get("audio"),
            "lossless": {"video": "converted", "audio": "identical_copy" if afam == "aac" else "converted"},
            "processing": f"converted to H.264 for iPhone (x264 {media.X264_PRESET}, CRF {media.X264_CRF}); "
                          + ("audio copied unchanged" if afam == "aac" else "audio converted to AAC 192 kb/s"),
            "convert_seconds": round(time.time() - start, 1),
            "ffmpeg_args": [a if not a.startswith("/") else os.path.basename(a) for a in cmd],
            "container_note": None, "source_format_ids": {"video": job.option.get("video_format_id"),
                                                          "audio": job.option.get("audio_format_id")},
            "verified": True, "notes": ["converted on request so it plays on iPhone; resolution, frame rate and duration unchanged"],
        }
        self._set(job, state="ready", progress=1.0, file_path=out, filename=filename, container="mp4",
                  content_type="video/mp4", size=os.path.getsize(out), report=report, finished=time.time(), speed=None, eta=None)
        log.info("job %s ready (converted) size=%s secs=%s", job.id, job.size, report["convert_seconds"])
