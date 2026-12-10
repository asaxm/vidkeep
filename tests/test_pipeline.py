"""End-to-end quality tests: real media files go through the real job pipeline (download ->
lossless assembly -> verification -> HTTP delivery) and the delivered file is compared with
the source streams using ffprobe, packet hashes and decoded-frame hashes."""
import hashlib
import json
import os
import subprocess
import urllib.parse

import pytest

from app import media
from tests.conftest import wait_job

FF = media.FFMPEG


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def frame_md5(path, kind):
    """MD5 of every *decoded* frame/sample block - equal output means no quality change at all."""
    r = subprocess.run([FF, "-nostdin", "-v", "error", "-i", path, "-map", f"0:{kind}:0", "-f", "md5", "-"], capture_output=True, check=True)
    return r.stdout.decode().strip()


def run_download(client, url, option_id=None, entry=None):
    r = client.post("/api/analyze", json={"url": url})
    assert r.status_code == 200, r.text
    a = r.json()
    e = a["entries"][0] if entry is None else next(x for x in a["entries"] if x["index"] == entry)
    oid = option_id or e["default_option_id"]
    r = client.post("/api/jobs", json={"analysis_id": a["analysis_id"], "entry": e["index"], "option_id": oid})
    assert r.status_code == 202, r.text
    j = r.json()
    v = wait_job(client, j["job_id"], j["token"])
    return a, e, v, j


def fetch_file(client, j, tmp_path, name="out"):
    r = client.get(f"/api/jobs/{j['job_id']}/file", params={"token": j["token"]})
    assert r.status_code == 200
    ext = r.headers["content-disposition"].rsplit(".", 1)[-1].strip('"')
    p = tmp_path / f"{name}.{ext}"
    p.write_bytes(r.content)
    return str(p), r


def src(samples, name):
    return os.path.join(samples, name)


def test_youtube_4k_hdr_default_is_highest_and_lossless(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://www.youtube.com/watch?v=vkdemo4khdr")
    assert e["default_option_id"] == "337+251"           # 4K HDR VP9 + original-language Opus
    assert v["state"] == "ready", v
    out, r = fetch_file(c, j, tmp_path)
    assert r.headers["content-type"] == "video/webm"     # VP9 + Opus kept exact in WebM
    s = media.summarize(media.probe(out))
    assert (s["video"]["width"], s["video"]["height"]) == (3840, 2160)
    assert s["video"]["codec"] == "vp9" and s["video"]["pix_fmt"] == "yuv420p10le"
    src_v = media.summarize(media.probe(src(samples, "yt_2160p_hdr_vp9.webm")))["video"]
    for k in ("color_transfer", "color_primaries", "color_space", "pix_fmt"):
        assert s["video"][k] == src_v[k], k                 # colour/HDR info identical to the platform's stream
    if src_v["color_transfer"]:                             # (some FFmpeg builds don't tag the synthetic sample)
        assert s["video"]["color_transfer"] == "smpte2084" and s["video"]["hdr"]
    assert s["audio"][0]["codec"] == "opus"
    assert frame_md5(out, "v") == frame_md5(src(samples, "yt_2160p_hdr_vp9.webm"), "v")
    assert frame_md5(out, "a") == frame_md5(src(samples, "yt_audio_opus.webm"), "a")   # original, not the dubbed track
    assert v["report"]["lossless"] == {"video": "identical", "audio": "identical"}
    assert v["report"]["ffmpeg_args"][v["report"]["ffmpeg_args"].index("-c") + 1] == "copy"


def test_mp4_compat_option_is_real_streams_and_lossless(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://www.youtube.com/watch?v=vkdemo4khdr", option_id="299+140")
    assert v["state"] == "ready"
    out, r = fetch_file(c, j, tmp_path)
    assert r.headers["content-type"] == "video/mp4"
    s = media.summarize(media.probe(out))
    assert (s["video"]["width"], s["video"]["height"], s["video"]["fps"]) == (1920, 1080, 60.0)
    assert frame_md5(out, "v") == frame_md5(src(samples, "yt_1080p60_h264.mp4"), "v")
    assert frame_md5(out, "a") == frame_md5(src(samples, "yt_audio_aac.m4a"), "a")
    # faststart: moov atom before mdat so phones can start playback immediately
    data = open(out, "rb").read(200000)
    assert data.find(b"moov") < data.find(b"mdat")


def test_portrait_reel_separate_streams(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://www.instagram.com/reel/VKDEMOREEL/")
    assert v["state"] == "ready"
    out, r = fetch_file(c, j, tmp_path)
    s = media.summarize(media.probe(out))
    assert (s["video"]["width"], s["video"]["height"]) == (1080, 1920)
    assert s["audio"] and s["audio"][0]["codec"] == "aac"
    assert v["report"]["lossless"] == {"video": "identical", "audio": "identical"}
    # Arabic title survives in the RFC 5987 filename*
    cd = r.headers["content-disposition"]
    assert "filename*=UTF-8''" in cd
    assert urllib.parse.unquote(cd.split("filename*=UTF-8''")[1]).startswith("تجربة")


def test_single_progressive_file_delivered_byte_identical_with_rotation(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://x.com/vidkeep/status/1000000000000000001")
    assert v["state"] == "ready"
    out, _ = fetch_file(c, j, tmp_path)
    assert sha256(out) == sha256(src(samples, "rotated_progressive.mp4"))
    s = media.summarize(media.probe(out))
    assert s["video"]["rotation"] in (90, 270) and (s["video"]["display_width"], s["video"]["display_height"]) == (1080, 1920)
    assert v["report"]["processing"] == "original file delivered unchanged"


def test_hls_mpegts_is_remuxed_to_real_mp4_without_reencoding(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://www.reddit.com/r/vidkeep/comments/vkdemo/hls_clip/")
    assert v["state"] == "ready"
    out, r = fetch_file(c, j, tmp_path)
    s = media.summarize(media.probe(out))
    assert "mp4" in s["format_name"]
    assert frame_md5(out, "v") == frame_md5(src(samples, "hls_720p_ts.mp4"), "v")
    assert frame_md5(out, "a") == frame_md5(src(samples, "hls_720p_ts.mp4"), "a")
    assert v["report"]["lossless"]["video"] in ("identical", "framing_only")
    assert v["report"]["lossless"]["audio"] in ("identical", "framing_only")


def test_hevc_hlg_and_51_eac3_keep_hdr_and_get_apple_tag(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://vimeo.com/900000001")
    assert v["state"] == "ready", v
    out, r = fetch_file(c, j, tmp_path)
    assert r.headers["content-type"] == "video/mp4"
    s = media.summarize(media.probe(out))
    assert s["video"]["codec"] == "hevc" and s["video"]["codec_tag"] == "hvc1"
    src_v = media.summarize(media.probe(src(samples, "hevc_hlg_hev1.mp4")))["video"]
    assert s["video"]["color_transfer"] == src_v["color_transfer"] and s["video"]["pix_fmt"] == "yuv420p10le"
    assert s["audio"][0]["codec"] == "eac3" and s["audio"][0]["channels"] == 6
    assert v["report"]["lossless"] == {"video": "identical", "audio": "identical"}


def test_av1_opus_goes_to_webm_losslessly(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://www.dailymotion.com/video/xvkdemo1")
    out, r = fetch_file(c, j, tmp_path)
    assert r.headers["content-type"] == "video/webm"
    assert v["report"]["lossless"] == {"video": "identical", "audio": "identical"}
    assert frame_md5(out, "v") == frame_md5(src(samples, "av1_1080p.mp4"), "v")


def test_silent_video_is_labelled(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://www.pinterest.com/pin/9000000000001/")
    assert e["silent"] is True
    assert v["state"] == "ready" and v["report"]["silent"] is True
    out, _ = fetch_file(c, j, tmp_path)
    assert sha256(out) == sha256(src(samples, "silent_720p.mp4"))


def test_watermarked_rendition_is_never_chosen_when_clean_exists(make_client, samples, tmp_path):
    c = make_client()
    a, e, v, j = run_download(c, "https://www.tiktok.com/@vidkeep/video/7000000000000000001")
    assert all(not o["watermarked"] for o in e["options"] + e["more_options"])
    out, _ = fetch_file(c, j, tmp_path)
    assert sha256(out) == sha256(src(samples, "tt_clean.mp4"))


def test_carousel_lets_user_choose_entry(make_client, samples, tmp_path):
    c = make_client()
    r = c.post("/api/analyze", json={"url": "https://www.instagram.com/p/VKDEMOCAROUSEL/"})
    a = r.json()
    assert a["kind"] == "multi" and len(a["entries"]) == 2
    _, e, v, j = run_download(c, "https://www.instagram.com/p/VKDEMOCAROUSEL/", entry=1)
    out, _ = fetch_file(c, j, tmp_path)
    assert sha256(out) == sha256(src(samples, "silent_720p.mp4"))


def test_remux_guard_refuses_encoding_commands():
    with pytest.raises(media.MediaError):
        media.REMUX_GUARD(["ffmpeg", "-i", "a", "-c:v", "libx264", "-c", "copy", "o.mp4"])
    with pytest.raises(media.MediaError):
        media.REMUX_GUARD(["ffmpeg", "-i", "a", "-vf", "scale=3840:2160", "-c", "copy", "o.mp4"])
    with pytest.raises(media.MediaError):
        media.REMUX_GUARD(["ffmpeg", "-i", "a", "o.mp4"])
    cmd = media.remux_command("v.webm", "a.webm", "o.webm", "webm", "vp9")
    assert cmd[cmd.index("-c") + 1] == "copy"


def test_no_encoder_invoked_during_job(make_client, samples, tmp_path, monkeypatch):
    """Spy on every subprocess the pipeline starts: only stream-copy remuxes and probes are allowed."""
    calls = []
    real_run = subprocess.run

    def spy(cmd, *a, **k):
        calls.append(list(cmd))
        return real_run(cmd, *a, **k)
    monkeypatch.setattr(media.subprocess, "run", spy)
    c = make_client()
    run_download(c, "https://www.youtube.com/watch?v=vkdemo4khdr")
    run_download(c, "https://vimeo.com/900000001")
    ff_calls = [x for x in calls if os.path.basename(x[0]).startswith("ffmpeg")]
    assert ff_calls
    for cmd in ff_calls:
        assert cmd[cmd.index("-c") + 1] == "copy", cmd
        assert not {"-c:v", "-c:a", "-vf", "-af", "-filter_complex", "-crf", "-b:v", "-s"} & set(cmd), cmd


def test_verification_blocks_wrong_output(tmp_path, samples):
    vs = media.summarize(media.probe(src(samples, "yt_1080p60_h264.mp4")))
    other = media.summarize(media.probe(src(samples, "reel_720x1280.mp4")))
    issues = media.verify(other, {"width": 1920, "height": 1080, "has_audio": True}, vs, None, 3)
    assert "resolution_changed" in issues and "audio_missing" in issues


def test_report_json_is_serialisable(make_client):
    c = make_client()
    _, _, v, _ = run_download(c, "https://www.instagram.com/reel/VKDEMOREEL/")
    json.dumps(v)


def test_filename_uses_measured_resolution(make_client, tmp_path):
    """TikTok-style: platform lists 1080x1920 but serves another size -> name reflects the real file."""
    c = make_client()
    a, e, v, j = run_download(c, "https://x.com/vidkeep/status/1000000000000000001")
    assert v["file"]["filename"].endswith("(1080p).mp4")


def test_vp9_with_aac_is_remuxed_losslessly_into_mp4(tmp_path, samples):
    """Instagram-style VP9 video + AAC audio -> MP4 (not MKV), bit-identical and decode-identical."""
    out = str(tmp_path / "o.mp4")
    v, a = src(samples, "yt_1080p60_vp9.webm"), src(samples, "yt_audio_aac.m4a")
    media.remux(v, a, out, "mp4", "vp9", None, 120)
    s = media.summarize(media.probe(out))
    assert s["video"]["codec"] == "vp9" and s["audio"][0]["codec"] == "aac" and "mp4" in s["format_name"]
    assert frame_md5(out, "v") == frame_md5(v, "v") and frame_md5(out, "a") == frame_md5(a, "a")
    vs = media.summarize(media.probe(v))
    assert media.compare_streams(v, vs, out, "v") == "identical"


def test_unlabelled_progressive_is_measured_and_iphone_option_offered(make_client, samples, tmp_path):
    c = make_client()
    a = c.post("/api/analyze", json={"url": "https://www.instagram.com/reel/VKDEMOVP9/"}).json()
    opts = a["entries"][0]["options"]
    best = opts[0]
    assert best["vcodec"] == "vp9" and best["container"] == "mp4" and not best["plays_everywhere"]   # highest quality first
    ios = next(o for o in opts if o["plays_everywhere"] and not o.get("converted"))
    assert (ios["width"], ios["height"], ios["vcodec"]) == (640, 360, "h264")                     # measured, not guessed
    _, _, v, j = run_download(c, "https://www.instagram.com/reel/VKDEMOVP9/", option_id=ios["id"])
    assert v["state"] == "ready" and v["file"]["container"] == "mp4"


def test_probe_file_fields_reads_real_values(samples):
    from app.extractor import probe_file_fields
    r = probe_file_fields(src(samples, "yt_360p_progressive.mp4"))
    assert r["width"] == 640 and r["height"] == 360 and r["vcodec"] == "avc1" and r["acodec"].startswith("mp4a")


def test_iphone_conversion_option_for_vp9_only_top_quality(make_client, samples, tmp_path):
    """Instagram-style: 1080p exists only in VP9 -> an explicit '1080p for iPhone' H.264 conversion is offered."""
    c = make_client()
    a = c.post("/api/analyze", json={"url": "https://www.instagram.com/reel/VKDEMOVP9/"}).json()
    e = a["entries"][0]
    assert e["default_option_id"] == "dash-1080v+dash-a"                     # original stays the default
    conv = next(o for o in e["options"] if o.get("converted"))
    assert conv["id"] == "dash-1080v+dash-a~h264" and conv["plays_everywhere"] and (conv["width"], conv["height"]) == (1920, 1080)
    # the browser needs the source codec to decide whether the phone can convert it itself
    assert conv["source_vcodec"] == "vp9" and any(o["id"] == "dash-1080v+dash-a" for o in e["options"])
    _, _, v, j = run_download(c, "https://www.instagram.com/reel/VKDEMOVP9/", option_id=conv["id"])
    assert v["state"] == "ready", v
    out, r = fetch_file(c, j, tmp_path)
    s = media.summarize(media.probe(out))
    src_v = media.summarize(media.probe(src(samples, "yt_1080p60_vp9.webm")))["video"]
    assert s["video"]["codec"] == "h264" and (s["video"]["width"], s["video"]["height"]) == (1920, 1080)
    assert abs(s["video"]["fps"] - src_v["fps"]) < 0.1
    assert frame_md5(out, "a") == frame_md5(src(samples, "yt_audio_aac.m4a"), "a")             # audio copied unchanged
    assert v["report"]["lossless"]["audio"] == "identical_copy" and v["report"]["processing"].startswith("converted")
    assert v["file"]["filename"].endswith("(1080p iPhone).mp4")
    # visual quality vs the VP9 original
    ssim = subprocess.run([FF, "-hide_banner", "-i", out, "-i", src(samples, "yt_1080p60_vp9.webm"), "-lavfi", "[0:v][1:v]ssim", "-f", "null", "-"],
                          capture_output=True).stderr.decode()
    all_ssim = float(ssim.split("All:")[1].split()[0])
    assert all_ssim > 0.97, all_ssim


def test_no_conversion_offered_when_iphone_version_exists_at_same_size():
    from app.formats import build_options
    info = {"formats": [
        {"format_id": "v9", "protocol": "https", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "vp09", "acodec": "none"},
        {"format_id": "h", "protocol": "https", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "avc1", "acodec": "none"},
        {"format_id": "a", "protocol": "https", "ext": "m4a", "vcodec": None, "acodec": "mp4a.40.2", "abr": 128},
    ]}
    assert not any(o.get("converted") for o in build_options(info)["options"])


def test_instagram_takes_the_clearer_sound_from_its_progressive_file(make_client, samples, tmp_path):
    """Seen live: Instagram's DASH audio is 66 kb/s HE-AAC while its progressive files carry AAC-LC.
    The 1080p video is paired with the better sound, copied bit for bit (no re-encoding)."""
    c = make_client()
    url = "https://www.instagram.com/reel/VKDEMOAUDIO/"
    e = c.post("/api/analyze", json={"url": url}).json()["entries"][0]
    top = e["options"][0]
    assert top["id"] == "dash-1080v+1" and (top["width"], top["height"]) == (1920, 1080), top
    _, _, v, j = run_download(c, url, option_id=top["id"])
    assert v["state"] == "ready", v
    out, _ = fetch_file(c, j, tmp_path)
    s = media.summarize(media.probe(out))
    assert s["video"]["codec"] == "vp9" and (s["video"]["width"], s["video"]["height"]) == (1920, 1080)
    assert s["audio"][0]["bit_rate"] > 100_000
    # sound copied packet for packet (ending with the picture)
    assert media.compare_prefix(src(samples, "ig_720_prog_128k.mp4"), out, "a") in ("identical", "identical_prefix")
    assert v["report"]["lossless"]["audio"] in ("identical", "identical_prefix")


def test_tiktok_takes_the_clearer_sound_from_its_own_download(make_client, samples, tmp_path):
    """Seen live: TikTok's play variants carried 32 kb/s HE-AACv2 while its own (watermarked) download file
    carried 128 kb/s AAC-LC. The clean picture gets that sound, copied packet for packet, ended with the
    picture (the download's outro is not included), and the watermarked picture is never used."""
    c = make_client()
    url = "https://www.tiktok.com/@vidkeep/video/7000000000000000777"
    e = c.post("/api/analyze", json={"url": url}).json()["entries"][0]
    assert e["default_option_id"] == "h264_540p_989516-0+download", [o["id"] for o in e["options"]]
    _, _, v, j = run_download(c, url, option_id=e["default_option_id"])
    assert v["state"] == "ready", v
    out, _ = fetch_file(c, j, tmp_path)
    s = media.summarize(media.probe(out))
    assert s["audio"][0]["bit_rate"] > 100_000 and abs(s["duration"] - 3) < 0.15, s["duration"]
    assert frame_md5(out, "v") == frame_md5(src(samples, "tt_h264_32k.mp4"), "v")          # clean picture, untouched
    assert v["report"]["lossless"]["video"] == "identical" and v["report"]["lossless"]["audio"] == "identical_prefix"

def test_effective_bitrate_compares_codecs_fairly():
    from app.formats import build_options
    info = {"formats": [
        {"format_id": "hevc", "protocol": "https", "ext": "mp4", "width": 576, "height": 1024, "vcodec": "h265", "acodec": "aac", "tbr": 331, "abr": 64},
        {"format_id": "avc", "protocol": "https", "ext": "mp4", "width": 576, "height": 1024, "vcodec": "h264", "acodec": "aac", "tbr": 989, "abr": 64},
        {"format_id": "hevc-hi", "protocol": "https", "ext": "mp4", "width": 576, "height": 1024, "vcodec": "h265", "acodec": "aac", "tbr": 800, "abr": 64},
    ]}
    assert build_options(info)["default_option_id"] == "hevc-hi"   # 800 × 1.5 beats 989 × 1.0
    info["formats"].pop()
    assert build_options(info)["default_option_id"] == "avc"       # 331 × 1.5 loses to 989
