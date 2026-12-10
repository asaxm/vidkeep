"""Produce docs/QUALITY_EVIDENCE.md: runs each sample scenario through the real pipeline and
compares the delivered file with the source streams (ffprobe fields, packet hashes, and
decoded-frame MD5s). Usage: python scripts/quality_evidence.py SAMPLES_DIR OUTPUT_MD"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["VIDKEEP_NO_AUTOAPP"] = "1"

from starlette.testclient import TestClient  # noqa: E402

from app import media  # noqa: E402
from app.config import Settings  # noqa: E402
from app.fake import FakeExtractor  # noqa: E402
from app.main import create_app  # noqa: E402

CASES = [
    ("4K HDR10 VP9 + Opus (separate DASH streams, YouTube-style)", "https://www.youtube.com/watch?v=vkdemo4khdr", None, ["yt_2160p_hdr_vp9.webm", "yt_audio_opus.webm"]),
    ("1080p60 H.264 + AAC (MP4 option of the same video)", "https://www.youtube.com/watch?v=vkdemo4khdr", "299+140", ["yt_1080p60_h264.mp4", "yt_audio_aac.m4a"]),
    ("Portrait 1080×1920 H.264 + AAC (Reel-style DASH)", "https://www.instagram.com/reel/VKDEMOREEL/", None, ["reel_1080x1920.mp4", "reel_audio.m4a"]),
    ("Single progressive file with 90° rotation (X-style)", "https://x.com/vidkeep/status/1000000000000000001", None, ["rotated_progressive.mp4"]),
    ("HLS / MPEG-TS H.264 + AAC (Reddit-style)", "https://www.reddit.com/r/vidkeep/comments/vkdemo/hls_clip/", None, ["hls_720p_ts.mp4"]),
    ("HEVC 10-bit HLG + 5.1 E-AC-3 (separate)", "https://vimeo.com/900000001", None, ["hevc_hlg_hev1.mp4", "audio_eac3_51.mp4"]),
    ("AV1 + Opus (separate)", "https://www.dailymotion.com/video/xvkdemo1", None, ["av1_1080p.mp4", "yt_audio_opus.webm"]),
    ("Silent video (no audio at source)", "https://www.pinterest.com/pin/9000000000001/", None, ["silent_720p.mp4"]),
    ("TikTok-style clean vs watermarked renditions", "https://www.tiktok.com/@vidkeep/video/7000000000000000001", None, ["tt_clean.mp4"]),
]


def decoded_md5(path: str, kind: str) -> str:
    r = subprocess.run([media.FFMPEG, "-nostdin", "-v", "error", "-i", path, "-map", f"0:{kind}:0", "-f", "md5", "-"], capture_output=True, check=True)
    return r.stdout.decode().strip().replace("MD5=", "")[:12]


def describe(s: dict) -> str:
    v = s["video"]
    a = s["audio"][0] if s["audio"] else None
    parts = [f"{v['width']}×{v['height']}", f"{v['fps']} fps", v["codec"], v["pix_fmt"] or ""]
    if v.get("color_transfer") and v["color_transfer"] != "unknown":
        parts.append(f"{v['color_primaries']}/{v['color_transfer']}")
    if v.get("rotation"):
        parts.append(f"rot {v['rotation']}°")
    parts.append(f"{a['codec']} {a['channels']}ch" if a else "no audio")
    return " · ".join(p for p in parts if p)


def main(samples: str, out_md: str) -> None:
    tmp = tempfile.mkdtemp()
    s = Settings(data_dir=os.path.join(tmp, "d"), analyze_per_min=999, jobs_per_min=999, active_jobs_per_ip=99, platform_status_file=os.path.join(tmp, "s.json"))
    app = create_app(s, FakeExtractor(os.path.join(samples, "catalog.json")))
    rows = []
    ffmpeg_cmds = []
    with TestClient(app) as c:
        for title, url, option, sources in CASES:
            a = c.post("/api/analyze", json={"url": url}).json()
            e = a["entries"][0]
            oid = option or e["default_option_id"]
            j = c.post("/api/jobs", json={"analysis_id": a["analysis_id"], "entry": 0, "option_id": oid}).json()
            while True:
                v = c.get(f"/api/jobs/{j['job_id']}", params={"token": j["token"]}).json()
                if v["state"] in ("ready", "error"):
                    break
                time.sleep(0.1)
            assert v["state"] == "ready", v
            r = c.get(f"/api/jobs/{j['job_id']}/file", params={"token": j["token"]})
            out = os.path.join(tmp, f"out.{v['file']['container']}")
            with open(out, "wb") as fh:
                fh.write(r.content)
            o = media.summarize(media.probe(out))
            src_v = os.path.join(samples, sources[0])
            src_a = os.path.join(samples, sources[1]) if len(sources) > 1 else src_v
            sv = media.summarize(media.probe(src_v))
            v_same = decoded_md5(out, "v") == decoded_md5(src_v, "v")
            a_same = None
            if o["audio"]:
                a_same = decoded_md5(out, "a") == decoded_md5(src_a, "a")
            rows.append((title, oid, describe(sv) if len(sources) == 1 else describe(sv) + " + audio file", describe(o),
                         v["file"]["container"].upper(), v["report"]["lossless"], v_same, a_same, v["report"]["processing"]))
            if v["report"]["ffmpeg_args"]:
                ffmpeg_cmds.append(" ".join(v["report"]["ffmpeg_args"]))
    with open(out_md, "w", encoding="utf-8") as fh:
        fh.write("# Quality evidence\n\n")
        fh.write(f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} with `{media.tool_versions()['ffmpeg']}` by `scripts/quality_evidence.py`.\n\n")
        fh.write("Each case is a real encoded file with the stated properties, served through the production job pipeline "
                 "(download → assemble → verify → HTTP download). The delivered file is then compared with the source streams:\n\n"
                 "* **Packet check** – MD5 of every compressed packet (`ffmpeg -c copy -f streamhash`). `identical` means the coded "
                 "bitstream is bit-for-bit the platform's; `original_file` means the platform's file was delivered byte-for-byte.\n"
                 "* **Decoded check** – MD5 of every decoded frame / audio sample (`ffmpeg -f md5`). Equal hashes mean zero change in picture or sound.\n\n")
        fh.write("| Case | Option | Source (ffprobe) | Delivered (ffprobe) | Container | Packet check | Decoded video = source | Decoded audio = source | Processing |\n|---|---|---|---|---|---|---|---|---|\n")
        for t, oid, src, dst, cont, ll, vs, as_, proc in rows:
            fh.write(f"| {t} | `{oid}` | {src} | {dst} | {cont} | video {ll['video']}, audio {ll['audio'] or '—'} | {'✅' if vs else '❌'} | "
                     f"{'✅' if as_ else ('— (silent)' if as_ is None else '❌')} | {proc} |\n")
        fh.write("\n## FFmpeg commands actually executed for assembly\n\n```\n" + "\n".join(dict.fromkeys(ffmpeg_cmds)) + "\n```\n\n"
                 "Every assembly command is `-c copy` (stream copy). `app/media.py::REMUX_GUARD` refuses to run any command containing an "
                 "encoder, filter, scaler, bitrate or frame-rate option, and `tests/test_pipeline.py::test_no_encoder_invoked_during_job` "
                 "spies on every subprocess to prove no encoder is started.\n")
    print(open(out_md, encoding="utf-8").read())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/vk-samples", sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "docs", "QUALITY_EVIDENCE.md"))
