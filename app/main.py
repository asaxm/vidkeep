"""HTTP layer (Starlette). Serves the single-page UI and the JSON API."""
from __future__ import annotations

import asyncio
import mimetypes
import contextlib
import hashlib
import hmac
import logging
import os
import secrets
import threading
import time
import urllib.parse
from collections import OrderedDict, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import diag, media, netguard
from .config import Settings, settings as default_settings
from .extractor import ExtractError, fetch_thumbnail
from .formats import build_options
from .jobs import JobManager
from .platforms import StatusRegistry, detect_platform, platform_from_extractor

log = logging.getLogger("vidkeep")
STATIC = os.path.join(os.path.dirname(__file__), "static")
mimetypes.add_type("text/javascript", ".mjs")  # ES modules must be served as JavaScript
ERROR_STATUS = {"invalid_url": 400, "blocked_destination": 400, "dns_failed": 400, "unsupported": 422, "rate_limited_local": 429,
                "server_busy": 503, "too_many_active": 429, "not_found": 404, "expired": 410, "forbidden": 403, "auth_required": 401}


class TTLCache:
    def __init__(self, ttl: int, maxsize: int):
        self.ttl, self.maxsize = ttl, maxsize
        self.data: OrderedDict[str, tuple[float, object]] = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            item = self.data.get(key)
            if not item or time.time() - item[0] > self.ttl:
                self.data.pop(key, None)
                return None
            return item[1]

    def set(self, key, value):
        with self.lock:
            self.data[key] = (time.time(), value)
            self.data.move_to_end(key)
            while len(self.data) > self.maxsize:
                self.data.popitem(last=False)


class RateLimiter:
    def __init__(self):
        self.hits: dict[tuple[str, str], deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, client: str, bucket: str, per_min: int) -> bool:
        if per_min <= 0:
            return True
        now = time.time()
        with self.lock:
            q = self.hits[(client, bucket)]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= per_min:
                return False
            q.append(now)
            return True


def err(code: str, status: int | None = None, **extra) -> JSONResponse:
    return JSONResponse({"error": {"code": code, **extra}}, status_code=status or ERROR_STATUS.get(code, 422))


def summarize_entry(entry: dict, index: int) -> dict:
    opts = build_options(entry)
    return {
        "index": index,
        "id": str(entry.get("id")) if entry.get("id") is not None else None,
        "title": entry.get("title") or entry.get("fulltitle") or "Untitled video",
        "uploader": entry.get("uploader") or entry.get("channel") or entry.get("creator"),
        "duration": entry.get("duration"),
        "has_thumbnail": bool(entry.get("thumbnail")),
        "is_live": bool(entry.get("is_live")),
        "options": opts["options"],
        "more_options": opts["more"],
        "default_option_id": opts["default_option_id"],
        "silent": opts["silent"],
        "audio_unknown": opts["audio_unknown"],
    }


def _smoke_loop(s: Settings, busy) -> None:
    """Keep the public support table honest: re-verify platforms with real downloads.
    Runs only while no visitor download is active (the free host has 512 MB of memory)."""
    diag.smoke_set(stage="waiting", next_run_in_s=300)
    time.sleep(300)
    while True:
        try:
            from scripts.smoke_test import run
            run(settings=s, busy=busy)
            diag.smoke_set(stage="done")
        except Exception as exc:  # noqa: BLE001
            log.exception("platform verification run failed")
            diag.smoke_set(stage="failed", error=type(exc).__name__)
        time.sleep(s.smoke_interval_h * 3600)


def hash_code(code: str, n: int = 2 ** 14, r: int = 8, p: int = 1) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(code.encode(), salt=salt, n=n, r=r, p=p, dklen=32)
    return f"scrypt${n}${r}${p}${salt.hex()}${dk.hex()}"


def check_code_hash(code: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, want = stored.split("$")
        if kind != "scrypt":
            return False
        dk = hashlib.scrypt(code.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32, maxmem=64 * 1024 * 1024)
        return hmac.compare_digest(dk.hex(), want)
    except (ValueError, TypeError):
        return False


def create_app(s: Settings | None = None, extractor=None) -> Starlette:
    s = s or default_settings
    os.makedirs(s.data_dir, exist_ok=True)
    proxy_host = urllib.parse.urlsplit(s.proxy_url).hostname if s.proxy_url else None
    netguard.install_guard({proxy_host} if proxy_host else None)
    if extractor is None:
        if s.fake_extractor:
            from .fake import FakeExtractor
            extractor = FakeExtractor(os.environ.get("VIDKEEP_FAKE_CATALOG", "/tmp/vk-samples/catalog.json"),
                                      chunk_delay=float(os.environ.get("VIDKEEP_FAKE_DELAY", "0.05")))
        else:
            from .extractor import YtDlpExtractor
            extractor = YtDlpExtractor(s)
    jobs = JobManager(s, extractor)
    if s.smoke_interval_h > 0 and getattr(extractor, "name", "") != "fake":
        threading.Thread(target=_smoke_loop, args=(s, jobs.busy), name="smoke", daemon=True).start()
    analyses = TTLCache(ttl=15 * 60, maxsize=200)
    thumbs = TTLCache(ttl=15 * 60, maxsize=100)
    limiter = RateLimiter()
    registry = StatusRegistry(s.platform_status_file)
    analyze_pool = ThreadPoolExecutor(max_workers=max(1, s.analyze_workers), thread_name_prefix="analyze")
    secret = (s.session_secret or secrets.token_hex(32)).encode()
    gate = s.access_code_hash or s.access_code
    # the session cookie is tied to the current code: changing the code signs everyone out
    session_value = hmac.new(secret, ("vk:" + gate).encode(), hashlib.sha256).hexdigest() if gate else None

    def code_ok(code: str) -> bool:
        if s.access_code_hash:
            return check_code_hash(code, s.access_code_hash)
        return hmac.compare_digest(hashlib.sha256(code.encode()).digest(), hashlib.sha256(s.access_code.encode()).digest())
    demo_mode = getattr(extractor, "name", "") == "fake"

    def client_ip(request: Request) -> str:
        if s.trust_proxy:
            fwd = request.headers.get("x-forwarded-for", "")
            parts = [p.strip() for p in fwd.split(",") if p.strip()]
            if parts:
                return parts[-1]
        return request.client.host if request.client else "unknown"

    def authorized(request: Request) -> bool:
        if not session_value:
            return True
        return hmac.compare_digest(request.cookies.get("vk_session", ""), session_value)

    async def run_blocking(fn, *args, timeout: float | None = None):
        loop = asyncio.get_running_loop()
        fut = loop.run_in_executor(analyze_pool, fn, *args)
        return await asyncio.wait_for(fut, timeout=timeout)

    async def json_body(request: Request) -> dict:
        if int(request.headers.get("content-length") or 0) > 16 * 1024:
            return {}
        try:
            data = await request.json()
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    # ------------------------------------------------------------------ routes
    # Asset URLs carry a content hash, so a phone never runs yesterday's script after a deploy.
    def _versioned_index() -> str:
        import hashlib
        import re
        with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as fh:
            html = fh.read()

        def stamp(m):
            path = os.path.join(STATIC, m.group(2))
            try:
                with open(path, "rb") as fh:
                    digest = hashlib.sha256(fh.read()).hexdigest()[:10]
            except OSError:
                return m.group(0)
            return f'{m.group(1)}/static/{m.group(2)}?v={digest}"'
        return re.sub(r'((?:src|href)=")/static/([\w./-]+\.(?:js|css))"', stamp, html)

    index_html = _versioned_index()

    async def index(request: Request):
        return HTMLResponse(index_html, headers={"Cache-Control": "no-cache"})

    async def health(request: Request):
        tools = media.tool_versions()
        ok = bool(tools.get("ffmpeg") and tools.get("ffprobe"))
        return JSONResponse({"ok": ok, "extractor": extractor.name, "extractor_version": extractor.version(),
                             "ffmpeg": tools.get("ffmpeg"), "jobs": jobs.counts(), "demo": demo_mode,
                             "diag": diag.snapshot(),
                             # which access gate is active (a fingerprint of the stored hash - reveals nothing)
                             "gate": ("hash:" + hashlib.sha256(s.access_code_hash.encode()).hexdigest()[:10]) if s.access_code_hash
                                     else ("env" if s.access_code else "open")},
                            status_code=200 if ok else 503)

    async def config(request: Request):
        return JSONResponse({"access_required": bool(session_value), "authorized": authorized(request),
                             "retention_minutes": s.retention_min, "max_duration_s": s.max_duration_s,
                             "max_filesize_mb": s.max_filesize_mb, "demo": demo_mode})

    async def session(request: Request):
        if not session_value:
            return JSONResponse({"ok": True})
        if not limiter.allow(client_ip(request), "session", 10):
            return err("rate_limited_local")
        body = await json_body(request)
        code = str(body.get("code", ""))
        if not code_ok(code.strip()):
            return err("forbidden")
        resp = JSONResponse({"ok": True})
        resp.set_cookie("vk_session", session_value, max_age=60 * 60 * 24 * 90, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https" or s.trust_proxy)
        return resp

    async def platforms(request: Request):
        data = registry.load()
        return JSONResponse({"generated_at": data.get("generated_at"), "environment": data.get("environment"),
                             "iphone_conversion": data.get("iphone_conversion"),
                             # what audio each platform offers vs what was delivered, and its loudness (no URLs)
                             "audio_audit": {k: [t["audio_audit"] for t in (v.get("tests") or []) if t.get("audio_audit")]
                                             for k, v in (data.get("platforms") or {}).items()
                                             if isinstance(v, dict) and any(t.get("audio_audit") for t in (v.get("tests") or []))},
                             "platforms": [p for p in registry.summary() if p["key"] not in s.disabled_platforms]})

    async def analyze(request: Request):
        if not authorized(request):
            return err("auth_required")
        ip = client_ip(request)
        if not limiter.allow(ip, "analyze", s.analyze_per_min):
            return err("rate_limited_local")
        body = await json_body(request)
        try:
            url = netguard.validate_user_url(str(body.get("url", "")), resolve=not demo_mode)
        except netguard.UrlRejected as e:
            return err(e.code)
        platform = detect_platform(url)
        if platform["key"] in s.disabled_platforms:
            return err("platform_disabled", 422, platform=platform["name"])
        try:
            info = await run_blocking(extractor.extract, url, timeout=s.analyze_timeout_s)
        except asyncio.TimeoutError:
            return err("network", 504, temporary=True)
        except ExtractError as e:
            # detail is the extractor's message with every URL removed (see extractor.redact)
            log.warning("analyze failed host=%s code=%s detail=%s", urllib.parse.urlsplit(url).hostname, e.code, e.detail[:300])
            return err(e.code, 422, temporary=e.temporary, detail=e.detail[:300])
        except Exception as e:  # noqa: BLE001
            log.error("analyze failed: %s", type(e).__name__)
            return err("extraction_failed", 500, temporary=True)
        platform = platform_from_extractor(info.get("extractor_key"), platform)
        if info.get("_type") in ("playlist", "multi_video"):
            raw = [e for e in (info.get("entries") or []) if e]
            if raw and all(e.get("_type") == "url" for e in raw):
                return err("playlist_not_supported", 422)
            entries = [(i, e) for i, e in enumerate(raw) if e.get("_type") != "url"][: s.max_entries]
        else:
            entries = [(0, info)]
        summaries = [summarize_entry(e, i) for i, e in entries]
        summaries = [x for x in summaries if x["options"]]
        if not summaries:
            return err("no_formats", 422)
        aid = secrets.token_urlsafe(16)
        analyses.set(aid, {
            "url": url, "platform": platform, "client": ip,
            "entries": {x["index"]: x for x in summaries},
            "thumbs": {i: e.get("thumbnail") for i, e in entries},
            "multi": len(summaries) > 1 or info.get("_type") in ("playlist", "multi_video"),
        })
        return JSONResponse({
            "analysis_id": aid, "platform": platform, "platform_status": registry.status_of(platform["key"]),
            "kind": "multi" if len(summaries) > 1 else "single", "title": info.get("title"),
            "entries": summaries,
        })

    async def thumb(request: Request):
        a = analyses.get(request.path_params["aid"])
        try:
            idx = int(request.path_params["idx"])
        except ValueError:
            return err("not_found")
        if not a or not a["thumbs"].get(idx):
            return Response(status_code=404)
        key = f"{request.path_params['aid']}:{idx}"
        cached = thumbs.get(key)
        if cached is None:
            try:
                cached = await run_blocking(fetch_thumbnail, a["thumbs"][idx], timeout=15)
            except (ExtractError, asyncio.TimeoutError):
                return Response(status_code=404)
            thumbs.set(key, cached)
        data, ctype = cached
        return Response(data, media_type=ctype, headers={"Cache-Control": "private, max-age=900"})

    async def create_job(request: Request):
        if not authorized(request):
            return err("auth_required")
        ip = client_ip(request)
        if not limiter.allow(ip, "jobs", s.jobs_per_min):
            return err("rate_limited_local")
        body = await json_body(request)
        a = analyses.get(str(body.get("analysis_id", "")))
        if not a:
            return err("analysis_expired", 410)
        try:
            idx = int(body.get("entry", 0))
        except (TypeError, ValueError):
            return err("not_found")
        entry = a["entries"].get(idx)
        option_id = str(body.get("option_id", ""))
        if not entry:
            return err("not_found")
        option = next((o for o in entry["options"] + entry["more_options"] if o["id"] == option_id), None)
        if not option:
            return err("quality_unavailable", 409, alternatives=entry["options"])
        try:
            job = jobs.submit(url=a["url"], option_id=option_id, entry_index=idx if a["multi"] else None,
                              entry_id=entry["id"] if a["multi"] else None, option=option, title=entry["title"],
                              platform=a["platform"], client=ip)
        except ExtractError as e:
            return err(e.code, temporary=e.temporary)
        return JSONResponse({"job_id": job.id, "token": job.token, "job": job.public(jobs.queue_position(job))}, status_code=202)

    def lookup(request: Request):
        token = request.query_params.get("token") or request.headers.get("x-job-token", "")
        return jobs.get(request.path_params["jid"], token)

    async def job_status(request: Request):
        job = lookup(request)
        if not job:
            return err("not_found")
        return JSONResponse(job.public(jobs.queue_position(job)), headers={"Cache-Control": "no-store"})

    async def job_cancel(request: Request):
        job = lookup(request)
        if not job:
            return err("not_found")
        jobs.cancel(job)
        return JSONResponse(job.public())

    async def job_file(request: Request):
        job = lookup(request)
        if not job:
            return err("not_found")
        if job.state == "expired" or (job.state == "ready" and not (job.file_path and os.path.exists(job.file_path))):
            return err("expired")
        if job.state != "ready":
            return err("not_ready", 409)
        name = job.filename or "video"
        ascii_name = name.encode("ascii", "ignore").decode().replace('"', "") or f"video.{job.container}"
        if ascii_name.startswith("."):
            ascii_name = "video" + ascii_name
        disp = "inline" if request.query_params.get("inline") == "1" else "attachment"
        headers = {
            "Content-Disposition": f"{disp}; filename=\"{ascii_name}\"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        }
        return FileResponse(job.file_path, media_type=job.content_type, headers=headers)

    routes = [
        Route("/", index),
        Route("/api/health", health),
        Route("/api/config", config),
        Route("/api/session", session, methods=["POST"]),
        Route("/api/platforms", platforms),
        Route("/api/analyze", analyze, methods=["POST"]),
        Route("/api/thumb/{aid}/{idx}", thumb),
        Route("/api/jobs", create_job, methods=["POST"]),
        Route("/api/jobs/{jid}", job_status),
        Route("/api/jobs/{jid}/cancel", job_cancel, methods=["POST"]),
        Route("/api/jobs/{jid}/file", job_file, methods=["GET", "HEAD"]),
        Mount("/static", app=StaticFiles(directory=STATIC), name="static"),
    ]

    class SecurityHeaders(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            start = time.time()
            resp = await call_next(request)
            resp.headers.setdefault("Content-Security-Policy",
                                    "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self'; "
                                    "script-src 'self'; connect-src 'self' blob:; worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            if request.url.path.startswith("/static/"):
                resp.headers["Cache-Control"] = ("public, max-age=31536000, immutable" if "v=" in request.url.query
                                                 else "no-cache")
            resp.headers.setdefault("Referrer-Policy", "no-referrer")
            resp.headers.setdefault("X-Frame-Options", "DENY")
            resp.headers.setdefault("X-Content-Type-Options", "nosniff")
            resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), clipboard-read=(self)")
            if request.url.path.startswith("/api/") and request.url.path not in ("/api/health",):
                # path only: never log query strings (job tokens) or request bodies (pasted links)
                log.info("%s %s %s %.0fms", request.method, request.url.path.split("/file")[0], resp.status_code, (time.time() - start) * 1000)
            return resp

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        yield
        jobs.shutdown()
        analyze_pool.shutdown(wait=False, cancel_futures=True)

    app = Starlette(routes=routes, middleware=[Middleware(SecurityHeaders)], lifespan=lifespan)
    app.state.jobs = jobs
    app.state.settings = s
    app.state.extractor = extractor
    return app


logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = create_app() if os.environ.get("VIDKEEP_NO_AUTOAPP") != "1" else None
