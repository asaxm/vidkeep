"""Extraction layer. The production implementation wraps yt-dlp; a fake implementation with
local sample media (``app/fake.py``) is used for automated tests and offline previews.

Each platform is handled by yt-dlp's own per-site extractor, so one broken site never
affects the others; all errors are mapped to stable error codes here.
"""
from __future__ import annotations

import copy
import os
import re
import shutil
import threading
import time
from typing import Callable, Protocol

import requests

from .formats import find_formats

_URL_RE = re.compile(r"https?://[^\s'\"<>]+")


def redact(text: str) -> str:
    """Remove URLs (signed media links, tokens) from any message before it is stored or logged."""
    return _URL_RE.sub(lambda m: m.group(0).split("/", 3)[2].split("?")[0] + "/[redacted]", str(text))[:500]


class ExtractError(Exception):
    def __init__(self, code: str, temporary: bool = False, detail: str = "", alternatives: list | None = None):
        super().__init__(code)
        self.code = code
        self.temporary = temporary
        self.detail = redact(detail)
        self.alternatives = alternatives or []


# (pattern, code, temporary) - order matters
_ERROR_PATTERNS: list[tuple[str, str, bool]] = [
    (r"unsupported url|no suitable extractor", "unsupported", False),
    (r"drm|widevine|playready|fairplay", "drm", False),
    (r"private video|this video is private|is private|account is private|private account", "private", False),
    (r"confirm your age|age[- ]restricted|age verification|inappropriate for some users", "age_restricted", False),
    (r"not a bot|captcha|bot detection|unusual traffic", "blocked_by_platform", True),
    (r"not available in your country|geo.?restrict|not available from your location|blocked it in your country", "geo_blocked", False),
    (r"members[- ]only|join this channel|premium members|requires payment|purchase|rental", "paywalled", False),
    (r"login|log in|sign in|cookies|authentication|requires an account|logged-in", "login_required", False),
    (r"has been removed|been deleted|no longer available|does not exist|video unavailable|not found|404|was removed|terminated|content isn.t available|post is unavailable", "unavailable", False),
    (r"is live|live event|premieres in|upcoming|not started", "live_not_supported", False),
    (r"no video formats|requested format is not available|no formats", "no_formats", False),
    (r"http error 429|too many requests|rate.?limit", "rate_limited", True),
    (r"http error 403|http error 410|forbidden", "access_denied", True),
    (r"timed out|timeout|temporarily|connection reset|connection refused|network is unreachable|name or service|getaddrinfo|ssl|remote end closed|incompleteread|http error 5\d\d", "network", True),
    (r"destination address is not allowed", "blocked_destination", False),
]


def classify(message: str) -> tuple[str, bool]:
    low = str(message).lower()
    for pattern, code, temporary in _ERROR_PATTERNS:
        if re.search(pattern, low):
            return code, temporary
    return "extraction_failed", False


ProgressCb = Callable[[str, dict], None]  # (role, hook_dict)


class Extractor(Protocol):
    name: str

    def version(self) -> str: ...
    def extract(self, url: str) -> dict: ...
    def download(self, url: str, option_id: str, entry_index: int | None, entry_id: str | None,
                 workdir: str, progress: ProgressCb, cancelled: Callable[[], bool], limits: dict) -> dict: ...


def pick_entry(info: dict, index: int | None, entry_id: str | None) -> dict:
    if info.get("_type") not in ("playlist", "multi_video"):
        return info
    entries = [e for e in (info.get("entries") or []) if e]
    if entry_id is not None:
        for e in entries:
            if str(e.get("id")) == str(entry_id):
                return e
    if index is not None and 0 <= index < len(entries):
        return entries[index]
    raise ExtractError("entry_not_found")


def check_limits(entry: dict, fmts: list[dict], limits: dict) -> None:
    dur = entry.get("duration")
    if dur and limits.get("max_duration_s") and dur > limits["max_duration_s"]:
        raise ExtractError("too_long")
    size = sum(int(f.get("filesize") or f.get("filesize_approx") or 0) for f in fmts)
    if size and limits.get("max_filesize") and size > limits["max_filesize"]:
        raise ExtractError("too_large")
    if entry.get("is_live") or entry.get("live_status") in ("is_live", "is_upcoming", "post_live"):
        raise ExtractError("live_not_supported")


class _Cancelled(Exception):
    pass


class _RedactingLogger:
    def __init__(self):
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def debug(self, msg):  # yt-dlp routes normal output here when quiet
        pass

    def info(self, msg):
        pass

    def warning(self, msg, *_, **__):
        if len(self.warnings) < 20:
            self.warnings.append(redact(msg))

    def error(self, msg):
        if len(self.errors) < 20:
            self.errors.append(redact(msg))


class YtDlpExtractor:
    name = "yt-dlp"

    def __init__(self, settings):
        self.s = settings
        import yt_dlp  # noqa: F401  (fail fast at startup if missing)
        self._lock = threading.Lock()

    def version(self) -> str:
        from yt_dlp.version import __version__
        return __version__

    def _params(self, workdir: str, logger: _RedactingLogger, hooks: list | None = None) -> dict:
        p = {
            "quiet": True,
            "no_warnings": False,
            "noprogress": True,
            "logger": logger,
            "noplaylist": True,  # a single video wins over its surrounding playlist
            "extract_flat": "in_playlist",
            "playlistend": self.s.max_entries + 1,
            "socket_timeout": 20,
            "retries": 3,
            "fragment_retries": 5,
            "extractor_retries": 2,
            "file_access_retries": 2,
            "concurrent_fragment_downloads": 4,
            # yt-dlp's own downloaders fetch everything; FFmpeg never touches the network.
            "external_downloader": {"default": "native"},
            "hls_prefer_native": True,
            "fixup": "never",
            "postprocessors": [],
            "writethumbnail": False,
            "writesubtitles": False,
            "restrictfilenames": True,
            "windowsfilenames": True,
            "overwrites": True,
            "continuedl": False,
            "cachedir": os.path.join(self.s.data_dir, "ytdlp-cache"),
            "outtmpl": {"default": os.path.join(workdir, "stream.%(format_id)s.%(ext)s")},
            "paths": {"home": workdir, "temp": workdir},
            "progress_hooks": hooks or [],
        }
        if self.s.cookies_file and os.path.isfile(self.s.cookies_file):
            # yt-dlp writes cookies back on exit: give each run its own copy.
            private = os.path.join(workdir, ".cookies.txt")
            shutil.copyfile(self.s.cookies_file, private)
            os.chmod(private, 0o600)
            p["cookiefile"] = private
        if self.s.proxy_url:
            p["proxy"] = self.s.proxy_url
        return p

    def _raise(self, exc: Exception, logger: _RedactingLogger) -> None:
        text = " ".join([str(exc)] + logger.errors[-3:])
        code, temporary = classify(text)
        raise ExtractError(code, temporary, text) from exc

    # Platforms answering inconsistently from cloud IPs (seen live: Dailymotion alternating between
    # "no formats", a reduced list and the full list) get a few quick, bounded retries.
    FLAKY = {"no_formats", "network", "rate_limited", "access_denied"}
    ATTEMPTS = 3

    def extract(self, url: str) -> dict:
        last: ExtractError | None = None
        for attempt in range(self.ATTEMPTS):
            try:
                return self._extract_once(url)
            except ExtractError as e:
                last = e
                if e.code not in self.FLAKY:
                    raise
                time.sleep(1.0 + attempt)
        assert last is not None
        raise last

    def _extract_once(self, url: str) -> dict:
        import tempfile

        import yt_dlp

        logger = _RedactingLogger()
        with tempfile.TemporaryDirectory(dir=self.s.data_dir) as tmp:
            try:
                with yt_dlp.YoutubeDL(self._params(tmp, logger)) as ydl:
                    info = ydl.extract_info(url, download=False)
                    clean = ydl.sanitize_info(info)

                    def opener(u, headers):
                        from yt_dlp.networking import Request
                        return ydl.urlopen(Request(u, headers=headers))
                    try:
                        enrich_unknown_formats(clean, tmp, opener=opener)
                    except Exception:  # noqa: BLE001 - enrichment is best effort
                        pass
                return clean
            except Exception as exc:  # noqa: BLE001 - every failure becomes a coded error
                self._raise(exc, logger)
        raise ExtractError("extraction_failed")

    def download(self, url, option_id, entry_index, entry_id, workdir, progress, cancelled, limits) -> dict:
        import yt_dlp

        logger = _RedactingLogger()
        role_by_fid: dict[str, str] = {}

        def hook(d: dict) -> None:
            if cancelled():
                raise _Cancelled()
            fid = str((d.get("info_dict") or {}).get("format_id"))
            progress(role_by_fid.get(fid, "video"), d)
            done = d.get("downloaded_bytes") or 0
            if limits.get("max_filesize") and done > limits["max_filesize"]:
                raise ExtractError("too_large")

        # yt-dlp builds its format selector once, at construction time, from params["format"].
        # A callable selector reading this mutable slot lets one instance download exactly the
        # chosen video stream, then exactly the chosen audio stream - no format-spec parsing.
        wanted: dict[str, str | None] = {"id": None}

        def select_exact(ctx):
            # extract_info(download=False) also runs the selector; before a stream is chosen,
            # return yt-dlp's own top-ranked format (formats are sorted worst -> best) so the
            # metadata pass succeeds. Nothing is downloaded during that pass.
            if wanted["id"] is None:
                return list(ctx["formats"][-1:])
            return [f for f in ctx["formats"] if str(f.get("format_id")) == wanted["id"]][:1]

        params = self._params(workdir, logger, [hook])
        params["format"] = select_exact
        try:
            with yt_dlp.YoutubeDL(params) as ydl:
                v = a = entry = None
                # Fresh, unexpired media URLs. If the chosen stream is missing from this answer,
                # ask again (bounded) before concluding the quality is really gone.
                for attempt in range(self.ATTEMPTS):
                    try:
                        info = ydl.extract_info(url, download=False)
                    except Exception as exc:  # noqa: BLE001
                        code, _ = classify(" ".join([str(exc)] + logger.errors[-3:]))
                        if code in self.FLAKY and attempt < self.ATTEMPTS - 1:
                            time.sleep(1.0 + attempt)
                            continue
                        raise
                    entry = pick_entry(info, entry_index, entry_id)
                    if entry.get("_type") == "url":
                        raise ExtractError("playlist_not_supported")
                    v, a = find_formats(entry, option_id)
                    if v is not None or attempt == self.ATTEMPTS - 1:
                        break
                    time.sleep(1.0 + attempt)
                if v is None or entry is None:
                    from .formats import build_options
                    raise ExtractError("quality_unavailable", alternatives=build_options(ydl.sanitize_info(entry))["options"])
                check_limits(entry, [f for f in (v, a) if f], limits)
                result = {"entry": ydl.sanitize_info(entry), "video": None, "audio": None, "video_format": ydl.sanitize_info(v), "audio_format": ydl.sanitize_info(a) if a else None}
                for role, fmt in (("video", v), ("audio", a)):
                    if fmt is None:
                        continue
                    role_by_fid[str(fmt["format_id"])] = role
                    wanted["id"] = str(fmt["format_id"])
                    target = copy.deepcopy(entry)
                    ydl.process_ie_result(target, download=True)
                    if cancelled():
                        raise _Cancelled()
                    path = ydl.prepare_filename({**entry, **fmt})
                    if not os.path.isfile(path):
                        found = [os.path.join(workdir, n) for n in os.listdir(workdir)
                                 if n.startswith("stream.") and not n.endswith((".part", ".ytdl", ".temp"))
                                 and os.path.join(workdir, n) not in (result["video"], )]
                        if not found:
                            raise ExtractError("download_failed", True, " ".join(logger.errors[-3:]))
                        path = max(found, key=os.path.getmtime)
                    result[role] = path
                return result
        except ExtractError:
            raise
        except _Cancelled:
            raise ExtractError("cancelled") from None
        except Exception as exc:  # noqa: BLE001
            if cancelled():
                raise ExtractError("cancelled") from exc
            self._raise(exc, logger)
        raise ExtractError("download_failed")


_CODEC_TAGS = {"h264": "avc1", "hevc": "hvc1", "vp9": "vp09", "av1": "av01", "vp8": "vp8",
               "aac": "mp4a.40.2", "opus": "opus", "mp3": "mp3", "ac3": "ac-3", "eac3": "ec-3", "vorbis": "vorbis"}


def probe_head(url: str, headers: dict | None, workdir: str, max_bytes: int = 512 * 1024, opener=None) -> dict | None:
    """Read only the first bytes of a progressive file (moov/header is at the start) and ffprobe them,
    to learn the real resolution and codecs of formats the platform lists without metadata.
    Goes through requests (covered by the network guard); FFmpeg only ever reads the local file."""
    import tempfile

    if not url.lower().startswith(("https://", "http://")):
        return None
    h = {k: v for k, v in (headers or {}).items() if k.lower() not in ("range", "accept-encoding")}
    h["Range"] = f"bytes=0-{max_bytes - 1}"
    if opener is not None:
        # through yt-dlp's own networking: the platform's cookies/impersonation apply (TikTok needs them)
        try:
            resp = opener(url, h)
            try:
                if getattr(resp, "status", 200) not in (200, 206):
                    return None
                data = resp.read(max_bytes)
            finally:
                resp.close()
        except Exception:  # noqa: BLE001 - best effort
            return None
        with tempfile.NamedTemporaryFile(dir=workdir, suffix=".head", delete=False) as fh:
            fh.write(data)
            path = fh.name
        try:
            return probe_file_fields(path)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
    try:
        with requests.get(url, headers=h, stream=True, timeout=(5, 10)) as r:
            if r.status_code not in (200, 206):
                return None
            with tempfile.NamedTemporaryFile(dir=workdir, suffix=".head", delete=False) as fh:
                path = fh.name
                got = 0
                for chunk in r.iter_content(64 * 1024):
                    fh.write(chunk)
                    got += len(chunk)
                    if got >= max_bytes:
                        break
    except requests.RequestException:
        return None
    try:
        return probe_file_fields(path)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def probe_file_fields(path: str) -> dict | None:
    from . import media
    try:
        s = media.summarize(media.probe(path, timeout=20))
    except media.MediaError:
        return None
    v = s.get("video")
    a = s["audio"][0] if s.get("audio") else None
    if (not v or not v.get("width")) and not a:
        return None
    out: dict = {"_probed": True}
    if v and v.get("width"):
        out.update(width=v["display_width"], height=v["display_height"], vcodec=_CODEC_TAGS.get(v["codec"], v["codec"]))
    out["acodec"] = _CODEC_TAGS.get(a["codec"], a["codec"]) if a else "none"
    if a:
        # the moov at the start of the file holds every sample size, so the bitrate is exact
        if a.get("bit_rate"):
            out["abr"] = round(a["bit_rate"] / 1000, 1)
        if a.get("sample_rate"):
            out["asr"] = a["sample_rate"]
        if a.get("channels"):
            out["audio_channels"] = a["channels"]
        if a.get("profile"):
            out["audio_profile"] = a["profile"]
    return out


def enrich_unknown_formats(info: dict, workdir: str, limit: int = 10, opener=None) -> None:
    """Measure what platforms leave out, from the first 512 KB of each file:
    * width/height/codecs of progressive files listed blank (seen live: Instagram's H.264 files);
    * the audio inside progressive files (bitrate, profile), because platforms serve the same video
      with very different audio (seen live: TikTok 32 kb/s HE-AACv2 in one variant, 64 kb/s AAC-LC in
      another; Instagram 66 kb/s HE-AAC in DASH but AAC-LC in its progressive files)."""
    import re
    from concurrent.futures import ThreadPoolExecutor

    from .formats import has_audio, is_audio_only, pixels, usable
    entries = info.get("entries") if info.get("_type") in ("playlist", "multi_video") else [info]
    todo: list[dict] = []
    for e in entries or []:
        fmts = [f for f in (e or {}).get("formats") or [] if usable(f) and str(f.get("protocol") or "https") in ("http", "https") and f.get("url")]
        blank = [f for f in fmts if not is_audio_only(f)
                 and (not f.get("width") or not f.get("vcodec") or f.get("vcodec") == "none" and not f.get("acodec"))]
        # audio of progressive files, largest pictures first (those are the ones that can win)
        av = sorted((f for f in fmts if not is_audio_only(f) and has_audio(f) is not False and not f.get("abr") and f not in blank),
                    key=pixels, reverse=True)
        todo += blank + av
    seen: dict[str, dict] = {}
    unique: list[dict] = []
    twins: list[tuple[dict, str]] = []
    for f in todo:
        # TikTok lists each file twice ("…-0", "…-1": two CDNs) - measure one, copy to the other
        stem = re.sub(r"-\d+$", "", str(f.get("format_id")))
        if stem in seen:
            twins.append((f, stem))
            continue
        seen[stem] = f
        unique.append(f)
    unique = unique[:limit]
    if not unique:
        return
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda f: probe_head(f["url"], f.get("http_headers"), workdir, opener=opener), unique))
    measured: dict[str, dict] = {}
    for f, res in zip(unique, results, strict=True):
        if res:
            f.update({k: v for k, v in res.items() if v is not None})
            measured[re.sub(r"-\d+$", "", str(f.get("format_id")))] = res
    for f, stem in twins:
        if stem in measured:
            f.update({k: v for k, v in measured[stem].items() if v is not None})


def fetch_thumbnail(url: str, max_bytes: int = 5 * 1024 * 1024) -> tuple[bytes, str]:
    """Fetch a thumbnail server-side (the platform CDN often blocks hot-linking). The process-wide
    network guard limits this to public addresses."""
    if not url.lower().startswith(("https://", "http://")):
        raise ExtractError("thumbnail_unavailable")
    try:
        with requests.get(url, stream=True, timeout=(5, 10), headers={"User-Agent": "Mozilla/5.0"}) as r:
            ctype = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
            if r.status_code != 200 or not ctype.startswith("image/") or ctype == "image/svg+xml":
                raise ExtractError("thumbnail_unavailable")
            buf = bytearray()
            for chunk in r.iter_content(64 * 1024):
                buf += chunk
                if len(buf) > max_bytes:
                    raise ExtractError("thumbnail_unavailable")
            return bytes(buf), ctype
    except requests.RequestException as exc:
        raise ExtractError("thumbnail_unavailable", True) from exc
