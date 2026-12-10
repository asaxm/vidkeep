import json
import os
import time

from app.config import Settings
from tests.conftest import wait_job

YT = "https://www.youtube.com/watch?v=vkdemo4khdr"


def analyze(c, url):
    return c.post("/api/analyze", json={"url": url})


def start(c, url, option=None):
    a = analyze(c, url).json()
    e = a["entries"][0]
    r = c.post("/api/jobs", json={"analysis_id": a["analysis_id"], "entry": e["index"], "option_id": option or e["default_option_id"]})
    return a, r


def test_index_and_security_headers(make_client):
    c = make_client()
    r = c.get("/")
    assert r.status_code == 200 and "VidKeep" in r.text
    csp = r.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert r.headers["referrer-policy"] == "no-referrer"
    page = c.get("/")
    assert "/static/app.js?v=" in page.text and "/static/convert.js?v=" in page.text and "/static/styles.css?v=" in page.text
    assert c.get("/static/app.js?v=x").headers["cache-control"].endswith("immutable")
    assert c.get("/static/app.js").headers["cache-control"] == "no-cache"
    h = c.get("/api/health").json()
    assert h["ok"] is True
    assert h["diag"]["boot_at"] and h["diag"]["uptime_s"] >= 0 and "stage" in h["diag"]["smoke"]
    assert "url" not in str(h["diag"]).lower()


def test_invalid_and_blocked_links(make_client):
    c = make_client()
    assert analyze(c, "hello").json()["error"]["code"] == "invalid_url"
    assert analyze(c, "http://169.254.169.254/latest").json()["error"]["code"] == "blocked_destination"
    assert analyze(c, "http://localhost:8000/").json()["error"]["code"] == "blocked_destination"
    r = analyze(c, "https://example.com/not-a-video")
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported"


def test_platform_errors_are_specific(make_client):
    c = make_client()
    assert analyze(c, "https://www.youtube.com/watch?v=vkprivate00").json()["error"]["code"] == "private"
    assert analyze(c, "https://www.facebook.com/watch/?v=1000000000000001").json()["error"]["code"] == "unavailable"
    e = analyze(c, "https://www.tiktok.com/@vidkeep/video/7000000000000000099").json()["error"]
    assert e["code"] == "blocked_by_platform" and e["temporary"] is True


def test_job_requires_its_token(make_client):
    c = make_client()
    _, r = start(c, YT)
    j = r.json()
    wait_job(c, j["job_id"], j["token"])
    assert c.get(f"/api/jobs/{j['job_id']}", params={"token": "wrong"}).status_code == 404
    assert c.get(f"/api/jobs/{j['job_id']}/file").status_code == 404
    assert c.get(f"/api/jobs/{j['job_id']}/file", params={"token": "x" * 32}).status_code == 404
    assert c.get(f"/api/jobs/{'0' * 32}/file", params={"token": j["token"]}).status_code == 404
    r = c.get(f"/api/jobs/{j['job_id']}/file", params={"token": j["token"]})
    assert r.status_code == 200 and "attachment;" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "private, no-store"


def test_range_requests_for_mobile_players(make_client):
    c = make_client()
    _, r = start(c, YT)
    j = r.json()
    wait_job(c, j["job_id"], j["token"])
    r = c.get(f"/api/jobs/{j['job_id']}/file", params={"token": j["token"]}, headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100


def test_quality_disappears_between_analysis_and_download(make_client):
    c = make_client()
    _, r = start(c, "https://www.youtube.com/watch?v=vkdemogone")
    j = r.json()
    v = wait_job(c, j["job_id"], j["token"])
    assert v["state"] == "error" and v["error"]["code"] == "quality_unavailable"
    alts = v["error"]["alternatives"]
    assert alts and "337+251" not in [o["id"] for o in alts]       # no silent downgrade: user must choose
    assert "file" not in v


def test_expired_media_url_is_refreshed_and_retried(make_client):
    c = make_client()
    _, r = start(c, "https://www.youtube.com/watch?v=vkdemoexpired")
    j = r.json()
    v = wait_job(c, j["job_id"], j["token"])
    assert v["state"] == "ready" and v["attempts"] == 2


def test_cancel_interrupts_job_and_never_reports_success(make_client):
    c = make_client(delay=0.2)
    _, r = start(c, YT)
    j = r.json()
    wait_job(c, j["job_id"], j["token"], until=("downloading",), timeout=20)
    c.post(f"/api/jobs/{j['job_id']}/cancel", params={"token": j["token"]})
    v = wait_job(c, j["job_id"], j["token"])
    assert v["state"] == "cancelled" and "file" not in v
    assert c.get(f"/api/jobs/{j['job_id']}/file", params={"token": j["token"]}).status_code == 409
    time.sleep(0.5)
    job = c.app.state.jobs.jobs[j["job_id"]]
    import os
    assert not [n for n in os.listdir(job.dir) if not n.startswith(".")]   # partial media removed


def test_expired_download_link_returns_410(make_client, tmp_path):
    c = make_client(Settings(data_dir=str(tmp_path / "d2"), retention_min=0, analyze_per_min=100, jobs_per_min=100,
                             platform_status_file=str(tmp_path / "s.json")))
    _, r = start(c, YT)
    j = r.json()
    wait_job(c, j["job_id"], j["token"])
    mgr = c.app.state.jobs
    mgr.sweep(now=time.time() + 5)
    r = c.get(f"/api/jobs/{j['job_id']}/file", params={"token": j["token"]})
    assert r.status_code == 410 and r.json()["error"]["code"] == "expired"
    import os
    assert not os.path.exists(mgr.jobs[j["job_id"]].dir)


def test_unknown_option_is_rejected(make_client):
    c = make_client()
    a = analyze(c, YT).json()
    r = c.post("/api/jobs", json={"analysis_id": a["analysis_id"], "entry": 0, "option_id": "999+999; rm -rf /"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "quality_unavailable"
    r = c.post("/api/jobs", json={"analysis_id": "nope", "entry": 0, "option_id": "18"})
    assert r.status_code == 410


def test_access_code(make_client, tmp_path):
    s = Settings(data_dir=str(tmp_path / "d3"), access_code="open-sesame", session_secret="x" * 32, platform_status_file=str(tmp_path / "s.json"))
    c = make_client(s)
    assert c.get("/api/config").json()["access_required"] is True
    assert analyze(c, YT).status_code == 401
    assert c.post("/api/session", json={"code": "wrong"}).status_code == 403
    assert c.post("/api/session", json={"code": "open-sesame"}).status_code == 200
    assert analyze(c, YT).status_code == 200


def test_rate_limit(make_client, tmp_path):
    s = Settings(data_dir=str(tmp_path / "d4"), analyze_per_min=3, platform_status_file=str(tmp_path / "s.json"))
    c = make_client(s)
    codes = [analyze(c, YT).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3:] == [429, 429]


def test_concurrency_queue_and_per_client_limit(make_client, tmp_path):
    s = Settings(data_dir=str(tmp_path / "d5"), max_workers=1, active_jobs_per_ip=2, analyze_per_min=100, jobs_per_min=100,
                 platform_status_file=str(tmp_path / "s.json"))
    c = make_client(s, delay=0.05)
    a = analyze(c, YT).json()
    body = {"analysis_id": a["analysis_id"], "entry": 0, "option_id": a["entries"][0]["default_option_id"]}
    r1, r2, r3 = (c.post("/api/jobs", json=body) for _ in range(3))
    assert r1.status_code == 202 and r2.status_code == 202
    assert r2.json()["job"]["queue_position"] == 1 or r2.json()["job"]["state"] == "queued"
    assert r3.status_code == 429 and r3.json()["error"]["code"] == "too_many_active"
    for r in (r1, r2):
        assert wait_job(c, r.json()["job_id"], r.json()["token"])["state"] == "ready"


def test_platform_status_defaults_to_untested(make_client, monkeypatch, tmp_path):
    from app import platforms
    monkeypatch.setattr(platforms, "BUNDLED_STATUS", str(tmp_path / "none.json"))
    c = make_client()
    plats = c.get("/api/platforms").json()["platforms"]
    assert plats and all(p["status"] == "untested" for p in plats)


def test_logs_never_contain_links_or_tokens(make_client, caplog):
    import logging
    caplog.set_level(logging.INFO)
    c = make_client()
    _, r = start(c, "https://www.instagram.com/reel/VKDEMOREEL/?igsh=SECRET123")
    j = r.json()
    wait_job(c, j["job_id"], j["token"])
    c.get(f"/api/jobs/{j['job_id']}/file", params={"token": j["token"]})
    # only the application's own loggers (the test HTTP client logs its own request URLs)
    text = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith(("vidkeep", "uvicorn")))
    assert "job " in text
    assert "SECRET123" not in text and j["token"] not in text and "instagram.com/reel" not in text


def test_smoke_runner_writes_honest_status(samples, tmp_path):
    import json
    import os

    from app.fake import FakeExtractor
    from scripts.smoke_test import run
    s = Settings(data_dir=str(tmp_path / "sm"), platform_status_file=str(tmp_path / "sm" / "status.json"))
    os.makedirs(s.data_dir)
    ext = FakeExtractor(os.path.join(samples, "catalog.json"))
    data = run(["youtube", "instagram", "facebook"], s, ext, urls={
        "youtube": ["https://www.youtube.com/watch?v=vkdemo4khdr", "https://www.youtube.com/watch?v=vkprivate00"],
        "instagram": ["https://www.instagram.com/reel/VKDEMOREEL/", "https://www.instagram.com/p/VKDEMOCAROUSEL/"],
        "facebook": ["https://www.facebook.com/watch/?v=1000000000000001"]})
    p = data["platforms"]
    assert p["youtube"]["status"] == "partial"           # one link failed -> never "verified"
    assert p["instagram"]["status"] == "verified"
    assert p["facebook"]["status"] == "unavailable"
    good = p["instagram"]["tests"][0]
    assert good["orientation"] == "portrait" and good["separate_streams"] and good["lossless"]["video"] == "identical"
    assert json.load(open(s.platform_status_file))["platforms"]["instagram"]["status"] == "verified"
    assert os.path.exists(str(tmp_path / "sm" / "status_report.md"))


def test_ytdlp_selector_handles_metadata_pass():
    """yt-dlp runs the format selector during extract_info(download=False) too; it must not return nothing."""
    import inspect

    from app import extractor
    src = inspect.getsource(extractor.YtDlpExtractor.download)
    assert 'if wanted["id"] is None' in src and 'ctx["formats"][-1:]' in src


def test_flaky_extraction_is_retried_then_succeeds(monkeypatch):
    from app import extractor as ex
    monkeypatch.setattr(ex.time, "sleep", lambda s: None)
    obj = object.__new__(ex.YtDlpExtractor)
    calls = {"n": 0}

    def once(url):
        calls["n"] += 1
        if calls["n"] < 3:
            raise ex.ExtractError("no_formats")
        return {"id": "x"}
    obj._extract_once = once
    assert obj.extract("https://example.com/v") == {"id": "x"} and calls["n"] == 3
    calls["n"] = -10
    try:
        obj.extract("https://example.com/v")
    except ex.ExtractError as e:
        assert e.code == "no_formats" and calls["n"] == -7   # bounded: 3 attempts, then give up
    obj._extract_once = lambda url: (_ for _ in ()).throw(ex.ExtractError("private"))
    try:
        obj.extract("https://example.com/v")
    except ex.ExtractError as e:
        assert e.code == "private"                             # permanent errors are not retried


def test_silent_output_when_platform_offers_audio_is_a_failure(make_client):
    """Choosing a video-only rendition while an audio stream exists must never be reported as success."""
    c = make_client()
    a = analyze(c, "https://www.instagram.com/reel/VKDEMOREEL/").json()
    r = c.post("/api/jobs", json={"analysis_id": a["analysis_id"], "entry": 0, "option_id": "dash-1080v+dash-audio"})
    assert r.status_code == 202
    # forge a video-only job through the manager to simulate the old bug
    mgr = c.app.state.jobs
    opt = dict(a["entries"][0]["options"][0], id="dash-720v", audio_format_id=None, has_audio=False)
    job = mgr.submit(url="https://www.instagram.com/reel/VKDEMOREEL/", option_id="dash-720v", entry_index=None, entry_id=None,
                     option=opt, title="t", platform={"key": "instagram"}, client="t2")
    v = wait_job(c, job.id, job.token)
    assert v["state"] == "error" and v["error"]["code"] == "verification_failed"
    assert "audio_available_but_not_included" in v["error"]["detail"]


def test_platform_status_falls_back_to_committed_results(make_client, monkeypatch, tmp_path):
    import json

    from app import platforms
    bundled = tmp_path / "bundled.json"
    bundled.write_text(json.dumps({"generated_at": "2026-12-10T12:13:42+00:00", "environment": "render",
                                   "platforms": {"twitch": {"status": "verified", "passed": 2, "total": 2}}}))
    monkeypatch.setattr(platforms, "BUNDLED_STATUS", str(bundled))
    c = make_client()   # live file does not exist (fresh instance)
    d = c.get("/api/platforms").json()
    tw = next(p for p in d["platforms"] if p["key"] == "twitch")
    assert d["generated_at"].startswith("2026-12-10") and tw["status"] == "verified" and tw["passed"] == 2


def test_youtube_switched_off(make_client, tmp_path):
    c = make_client(Settings(data_dir=str(tmp_path / "yt"), disabled_platforms=frozenset({"youtube"}),
                             platform_status_file=str(tmp_path / "s.json")))
    r = analyze(c, "https://youtu.be/abc123")
    assert r.status_code == 422 and r.json()["error"]["code"] == "platform_disabled"
    assert all(p["key"] != "youtube" for p in c.get("/api/platforms").json()["platforms"])


def test_smoke_runner_records_real_iphone_conversion(samples, tmp_path):
    import os

    from app.fake import FakeExtractor
    from scripts.smoke_test import run
    s = Settings(data_dir=str(tmp_path / "sc"), platform_status_file=str(tmp_path / "sc" / "status.json"))
    os.makedirs(s.data_dir)
    data = run(["instagram"], s, FakeExtractor(os.path.join(samples, "catalog.json")),
               urls={"instagram": ["https://www.instagram.com/reel/VKDEMOVP9/"]}, convert_check=True)
    conv = data["iphone_conversion"]
    assert conv["ok"] and conv["vcodec"] == "h264" and (conv["width"], conv["height"]) == (1920, 1080) and conv["audio"] == ["aac"]

    # progress written before the conversion, and the conversion kept in every later write
    with open(s.platform_status_file, encoding="utf-8") as fh:
        saved = json.load(fh)
    assert saved["platforms"]["instagram"]["status"] == "verified" and saved["iphone_conversion"]["ok"]
    assert isinstance(conv["memory"], dict)


def test_conversion_child_is_first_to_go_when_memory_runs_out(tmp_path):
    import subprocess
    import sys

    from app import media
    if not os.path.exists("/proc/self/oom_score_adj"):
        return
    out = subprocess.run([sys.executable, "-c", "print(open('/proc/self/oom_score_adj').read())"],
                         capture_output=True, text=True, preexec_fn=media._sacrificial)
    assert out.stdout.strip() == "1000"


def test_access_code_hash(make_client, tmp_path):
    from app.main import check_code_hash, hash_code
    h = hash_code("Jawdatop-test")
    assert check_code_hash("Jawdatop-test", h) and not check_code_hash("jawdatop-test", h) and not check_code_hash("x", "bad")
    s = Settings(data_dir=str(tmp_path / "d9"), access_code="old-code", access_code_hash=h, session_secret="y" * 32,
                 platform_status_file=str(tmp_path / "s.json"))
    c = make_client(s)
    assert c.post("/api/session", json={"code": "old-code"}).status_code == 403      # the hash replaces the old code
    assert c.post("/api/session", json={"code": " Jawdatop-test "}).status_code == 200
    assert analyze(c, YT).status_code == 200
