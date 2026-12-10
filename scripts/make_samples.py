"""Generate sample media + a fake-extractor catalog that mirrors real platform format lists.

Usage: python scripts/make_samples.py OUTPUT_DIR
Creates OUTPUT_DIR/catalog.json and the media files it references. Used by the automated
tests and by demo mode (VIDKEEP_FAKE_EXTRACTOR=1). Every format here is a genuinely encoded
file with the codecs/resolutions/frame rates/HDR flags it claims, so ffprobe checks are real.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

FF = os.environ.get("FFMPEG_PATH", "ffmpeg")
DUR = "3"


def ff(*args: str) -> None:
    cmd = [FF, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *args]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise SystemExit(f"ffmpeg failed: {' '.join(cmd)}\n{r.stderr.decode()}")


def vsrc(w: int, h: int, fps: int, dur: str = DUR) -> list[str]:
    return ["-f", "lavfi", "-i", f"testsrc2=size={w}x{h}:rate={fps}:duration={dur}"]


def asrc(dur: str = DUR, freq: int = 440, layout: str = "stereo") -> list[str]:
    return ["-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=48000:duration={dur}", "-ac", "2" if layout == "stereo" else "6"]


def size(p: str) -> int:
    return os.path.getsize(p)


def main(out: str) -> None:
    os.makedirs(out, exist_ok=True)
    P = lambda n: os.path.join(out, n)  # noqa: E731
    x264 = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]

    # --- YouTube-like: separate DASH streams, several codecs, HDR 4K, original + dubbed audio
    ff(*vsrc(1920, 1080, 60), *x264, "-an", "-movflags", "+faststart", P("yt_1080p60_h264.mp4"))
    ff(*vsrc(1920, 1080, 60), "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1", "-b:v", "3M", "-an", P("yt_1080p60_vp9.webm"))
    ff(*vsrc(3840, 2160, 30, "2"), "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1", "-b:v", "8M",
       "-pix_fmt", "yuv420p10le", "-profile:v", "2", "-color_primaries", "bt2020", "-color_trc", "smpte2084",
       "-colorspace", "bt2020nc", "-color_range", "tv", "-an", P("yt_2160p_hdr_vp9.webm"))
    ff(*vsrc(640, 360, 30), *asrc(), *x264, "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", P("yt_360p_progressive.mp4"))
    ff(*asrc(), "-c:a", "aac", "-b:a", "128k", "-vn", P("yt_audio_aac.m4a"))
    ff(*asrc(), "-c:a", "libopus", "-b:a", "128k", "-vn", P("yt_audio_opus.webm"))
    ff(*asrc(freq=660), "-c:a", "libopus", "-b:a", "160k", "-vn", P("yt_audio_dub_opus.webm"))

    yt_formats = [
        {"format_id": "18", "ext": "mp4", "width": 640, "height": 360, "fps": 30, "vcodec": "avc1.42001E", "acodec": "mp4a.40.2", "tbr": 500, "filesize": size(P("yt_360p_progressive.mp4")), "protocol": "https", "_path": "yt_360p_progressive.mp4", "dynamic_range": "SDR"},
        {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 129.5, "tbr": 129.5, "asr": 48000, "audio_channels": 2, "language": "en", "language_preference": 10, "format_note": "English original, medium", "filesize": size(P("yt_audio_aac.m4a")), "protocol": "https", "_path": "yt_audio_aac.m4a", "resolution": "audio only"},
        {"format_id": "251", "ext": "webm", "vcodec": "none", "acodec": "opus", "abr": 135.0, "tbr": 135.0, "asr": 48000, "audio_channels": 2, "language": "en", "language_preference": 10, "format_note": "English original, medium", "filesize": size(P("yt_audio_opus.webm")), "protocol": "https", "_path": "yt_audio_opus.webm", "resolution": "audio only"},
        {"format_id": "251-1", "ext": "webm", "vcodec": "none", "acodec": "opus", "abr": 160.0, "tbr": 160.0, "asr": 48000, "audio_channels": 2, "language": "es", "language_preference": -1, "format_note": "Spanish, medium", "filesize": size(P("yt_audio_dub_opus.webm")), "protocol": "https", "_path": "yt_audio_dub_opus.webm", "resolution": "audio only"},
        {"format_id": "299", "ext": "mp4", "width": 1920, "height": 1080, "fps": 60, "vcodec": "avc1.64002a", "acodec": "none", "tbr": 4500, "filesize": size(P("yt_1080p60_h264.mp4")), "protocol": "https", "_path": "yt_1080p60_h264.mp4", "dynamic_range": "SDR"},
        {"format_id": "303", "ext": "webm", "width": 1920, "height": 1080, "fps": 60, "vcodec": "vp09.00.41.08", "acodec": "none", "tbr": 3000, "filesize": size(P("yt_1080p60_vp9.webm")), "protocol": "https", "_path": "yt_1080p60_vp9.webm", "dynamic_range": "SDR"},
        {"format_id": "337", "ext": "webm", "width": 3840, "height": 2160, "fps": 30, "vcodec": "vp09.02.51.10.01.09.16.09.00", "acodec": "none", "tbr": 8000, "filesize_approx": size(P("yt_2160p_hdr_vp9.webm")), "protocol": "https", "_path": "yt_2160p_hdr_vp9.webm", "dynamic_range": "HDR10"},
        {"format_id": "sb0", "ext": "mhtml", "vcodec": "none", "acodec": "none", "protocol": "mhtml", "format_note": "storyboard"},
    ]
    catalog = {
        "https://www.youtube.com/watch?v=vkdemo4khdr": {"info": {
            "id": "vkdemo4khdr", "title": "Demo — 4K HDR landscape (YouTube-style DASH)", "duration": 2,
            "uploader": "VidKeep samples", "extractor_key": "Youtube", "webpage_url": "https://www.youtube.com/watch?v=vkdemo4khdr",
            "thumbnail": None, "formats": yt_formats}},
    }
    # Same video, but the 4K rendition disappears between analysis and download.
    catalog["https://www.youtube.com/watch?v=vkdemogone"] = {
        "info": json.loads(json.dumps(catalog["https://www.youtube.com/watch?v=vkdemo4khdr"]["info"])),
        "formats_on_download": ["18", "140", "251", "251-1", "299", "303"]}
    catalog["https://www.youtube.com/watch?v=vkdemogone"]["info"].update(id="vkdemogone", title="Demo — quality disappears")
    # Expired-link simulation: first download attempt gets HTTP 403, the retry (fresh extraction) works.
    catalog["https://www.youtube.com/watch?v=vkdemoexpired"] = {
        "info": json.loads(json.dumps(catalog["https://www.youtube.com/watch?v=vkdemo4khdr"]["info"])),
        "fail_download_times": 1, "fail_code": "access_denied"}
    catalog["https://www.youtube.com/watch?v=vkdemoexpired"]["info"].update(id="vkdemoexpired", title="Demo — expired media URL")

    # --- Portrait reel: separate H.264 + AAC (Instagram/TikTok DASH style)
    ff(*vsrc(1080, 1920, 30), *x264, "-an", P("reel_1080x1920.mp4"))
    ff(*asrc(), "-c:a", "aac", "-b:a", "128k", "-vn", P("reel_audio.m4a"))
    ff(*vsrc(720, 1280, 30), *x264, "-an", P("reel_720x1280.mp4"))
    catalog["https://www.instagram.com/reel/VKDEMOREEL/"] = {"info": {
        "id": "VKDEMOREEL", "title": "تجربة — ريل عمودي (Portrait reel demo)", "duration": 3, "uploader": "vidkeep.samples",
        "extractor_key": "Instagram", "thumbnail": None, "formats": [
            {"format_id": "dash-1080v", "ext": "mp4", "width": 1080, "height": 1920, "fps": 30, "vcodec": "avc1.640028", "acodec": "none", "tbr": 2500, "filesize": size(P("reel_1080x1920.mp4")), "protocol": "https", "_path": "reel_1080x1920.mp4"},
            {"format_id": "dash-720v", "ext": "mp4", "width": 720, "height": 1280, "fps": 30, "vcodec": "avc1.64001f", "acodec": "none", "tbr": 1200, "filesize": size(P("reel_720x1280.mp4")), "protocol": "https", "_path": "reel_720x1280.mp4"},
            {"format_id": "dash-audio", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "abr": 128, "tbr": 128, "filesize": size(P("reel_audio.m4a")), "protocol": "https", "_path": "reel_audio.m4a"},
        ]}}

    # --- Phone recording with rotation metadata, single progressive file (must be delivered byte-identical)
    ff(*vsrc(1920, 1080, 30), *asrc(), *x264, "-c:a", "aac", "-b:a", "128k", "-metadata:s:v:0", "rotate=90", "-movflags", "+faststart", P("rotated_tmp.mp4"))
    ff("-display_rotation:v:0", "90", "-i", P("rotated_tmp.mp4"), "-c", "copy", "-movflags", "+faststart", P("rotated_progressive.mp4"))
    os.remove(P("rotated_tmp.mp4"))
    catalog["https://x.com/vidkeep/status/1000000000000000001"] = {"info": {
        "id": "1000000000000000001", "title": "Demo — rotated phone clip (single file)", "duration": 3, "uploader": "vidkeep",
        "extractor_key": "Twitter", "thumbnail": None, "formats": [
            {"format_id": "http-2176", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": None, "acodec": None, "tbr": 2176, "protocol": "https", "_path": "rotated_progressive.mp4"},
        ]}}

    # --- HLS (MPEG-TS segments joined, saved with .mp4 name) H.264 + AAC -> must be remuxed to real MP4
    ff(*vsrc(1280, 720, 30), *asrc(), *x264, "-c:a", "aac", "-b:a", "128k", "-f", "mpegts", P("hls_720p_ts.mp4"))
    catalog["https://www.reddit.com/r/vidkeep/comments/vkdemo/hls_clip/"] = {"info": {
        "id": "vkdemo", "title": "Demo — HLS stream (MPEG-TS)", "duration": 3, "extractor_key": "Reddit", "thumbnail": None, "formats": [
            {"format_id": "hls-2000", "ext": "mp4", "width": 1280, "height": 720, "fps": 30, "vcodec": "avc1.64001f", "acodec": "mp4a.40.2", "tbr": 2000, "protocol": "m3u8_native", "_path": "hls_720p_ts.mp4"},
        ]}}

    # --- HEVC (hev1 tag) 10-bit HLG + AAC separate -> MP4 with hvc1 tag, HDR metadata kept
    ff(*vsrc(1280, 720, 30), "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", "log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc",
       "-pix_fmt", "yuv420p10le", "-tag:v", "hev1", "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", "-an", P("hevc_hlg_hev1.mp4"))
    ff(*asrc(layout="5.1"), "-c:a", "eac3", "-b:a", "384k", "-vn", P("audio_eac3_51.mp4"))
    catalog["https://vimeo.com/900000001"] = {"info": {
        "id": "900000001", "title": "Demo — HEVC HLG + 5.1 E-AC-3", "duration": 3, "extractor_key": "Vimeo", "thumbnail": None, "formats": [
            {"format_id": "dash-hevc-720", "ext": "mp4", "width": 1280, "height": 720, "fps": 30, "vcodec": "hev1.2.4.L93.90", "acodec": "none", "tbr": 3000, "dynamic_range": "HLG", "protocol": "http_dash_segments", "_path": "hevc_hlg_hev1.mp4"},
            {"format_id": "dash-eac3", "ext": "m4a", "vcodec": "none", "acodec": "ec-3", "abr": 384, "audio_channels": 6, "protocol": "http_dash_segments", "_path": "audio_eac3_51.mp4"},
        ]}}

    # --- AV1 + Opus -> WebM
    ff(*vsrc(1920, 1080, 30), "-c:v", "libsvtav1", "-preset", "12", "-pix_fmt", "yuv420p", "-an", P("av1_1080p.mp4"))
    catalog["https://www.dailymotion.com/video/xvkdemo1"] = {"info": {
        "id": "xvkdemo1", "title": "Demo — AV1 + Opus", "duration": 3, "extractor_key": "Dailymotion", "thumbnail": None, "formats": [
            {"format_id": "av1-1080", "ext": "mp4", "width": 1920, "height": 1080, "fps": 30, "vcodec": "av01.0.08M.08", "acodec": "none", "tbr": 2000, "protocol": "https", "_path": "av1_1080p.mp4"},
            {"format_id": "opus-160", "ext": "webm", "vcodec": "none", "acodec": "opus", "abr": 128, "protocol": "https", "_path": "yt_audio_opus.webm"},
        ]}}

    # --- Silent video (no audio anywhere)
    ff(*vsrc(1280, 720, 24), *x264, "-an", "-movflags", "+faststart", P("silent_720p.mp4"))
    catalog["https://www.pinterest.com/pin/9000000000001/"] = {"info": {
        "id": "9000000000001", "title": "Demo — silent pin video", "duration": 3, "extractor_key": "Pinterest", "thumbnail": None, "formats": [
            {"format_id": "V_720P", "ext": "mp4", "width": 1280, "height": 720, "fps": 24, "vcodec": "avc1.4d401f", "acodec": "none", "protocol": "https", "_path": "silent_720p.mp4"},
        ]}}

    # --- TikTok-like: watermarked download vs clean play address
    ff(*vsrc(1080, 1920, 30), *asrc(), *x264, "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", P("tt_clean.mp4"))
    ff(*vsrc(1080, 1920, 30), *asrc(), *x264, "-vf", "drawbox=x=20:y=20:w=200:h=60:color=white@0.8:t=fill", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", P("tt_watermarked.mp4"))
    catalog["https://www.tiktok.com/@vidkeep/video/7000000000000000001"] = {"info": {
        "id": "7000000000000000001", "title": "Demo — TikTok (clean vs watermarked)", "duration": 3, "extractor_key": "TikTok", "thumbnail": None, "formats": [
            {"format_id": "download", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "h264", "acodec": "aac", "format_note": "watermarked", "preference": -2, "protocol": "https", "_path": "tt_watermarked.mp4"},
            {"format_id": "play_addr", "ext": "mp4", "width": 1080, "height": 1920, "fps": 30, "vcodec": "h264", "acodec": "aac", "protocol": "https", "_path": "tt_clean.mp4"},
        ]}}

    # --- Multi-video post (carousel)
    catalog["https://www.instagram.com/p/VKDEMOCAROUSEL/"] = {"info": {
        "_type": "playlist", "id": "VKDEMOCAROUSEL", "title": "Demo — carousel with 2 videos", "extractor_key": "Instagram", "entries": [
            {**catalog["https://www.instagram.com/reel/VKDEMOREEL/"]["info"], "id": "c1", "title": "Carousel video 1"},
            {**catalog["https://www.pinterest.com/pin/9000000000001/"]["info"], "id": "c2", "title": "Carousel video 2", "extractor_key": "Instagram"},
        ]}}

    # --- Instagram as served to cloud servers (seen live): 1080p only as VP9 DASH (+ AAC audio),
    #     H.264 only as a progressive file that is listed without resolution or codecs.
    catalog["https://www.instagram.com/reel/VKDEMOVP9/"] = {"info": {
        "id": "VKDEMOVP9", "title": "Demo — Instagram VP9 1080p + unlabelled H.264", "duration": 3, "extractor_key": "Instagram",
        "thumbnail": None, "formats": [
            {"format_id": "dash-1080v", "ext": "mp4", "width": 1920, "height": 1080, "vcodec": "vp09.00.40.08", "acodec": "none", "tbr": 3000, "protocol": "https", "_path": "yt_1080p60_vp9.webm"},
            {"format_id": "dash-a", "ext": "m4a", "vcodec": None, "acodec": "mp4a.40.2", "abr": 128, "protocol": "https", "_path": "yt_audio_aac.m4a"},
            {"format_id": "1", "ext": "mp4", "vcodec": None, "acodec": None, "protocol": "https", "_path": "yt_360p_progressive.mp4", "_unlabelled": True},
        ]}}

    # --- Same video, different sound (seen live): Instagram's DASH audio is low-bitrate HE-AAC while its
    # progressive files carry AAC-LC; TikTok's HEVC variant has 32 kb/s sound, its H.264 variant 128 kb/s.
    ff(*asrc(), "-c:a", "aac", "-b:a", "48k", "-vn", P("ig_audio_low.m4a"))
    ff(*vsrc(720, 1280, 30), *asrc(), *x264, "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", P("ig_720_prog_128k.mp4"))
    catalog["https://www.instagram.com/reel/VKDEMOAUDIO/"] = {"info": {
        "id": "VKDEMOAUDIO", "title": "Demo — Instagram better sound in progressive file", "duration": 3, "extractor_key": "Instagram",
        "thumbnail": None, "formats": [
            {"format_id": "dash-1080v", "ext": "mp4", "width": 1920, "height": 1080, "vcodec": "vp09.00.40.08", "acodec": "none", "tbr": 3000, "protocol": "https", "_path": "yt_1080p60_vp9.webm"},
            {"format_id": "dash-a", "ext": "m4a", "vcodec": None, "acodec": "mp4a.40.5", "abr": 48, "asr": 48000, "protocol": "https", "_path": "ig_audio_low.m4a"},
            {"format_id": "1", "ext": "mp4", "vcodec": None, "acodec": None, "protocol": "https", "_path": "ig_720_prog_128k.mp4", "_unlabelled": True},
        ]}}
    ff(*vsrc(576, 1024, 30), *asrc(), "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-tag:v", "hvc1",
       "-c:a", "aac", "-b:a", "32k", "-movflags", "+faststart", P("tt_hevc_32k.mp4"))
    ff(*vsrc(576, 1024, 30), *asrc(), *x264, "-c:a", "aac", "-b:a", "32k", "-movflags", "+faststart", P("tt_h264_32k.mp4"))
    # TikTok's own download: same picture with a watermark, a 2 s outro, and the clearer sound
    ff(*vsrc(576, 1024, 30, "5"), *asrc("5"), *x264, "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", P("tt_download_128k.mp4"))
    catalog["https://www.tiktok.com/@vidkeep/video/7000000000000000777"] = {"info": {
        "id": "7000000000000000777", "title": "Demo — TikTok variants with different sound", "duration": 3, "extractor_key": "TikTok",
        "thumbnail": None, "formats": [
            {"format_id": "download", "ext": "mp4", "width": 576, "height": 1024, "vcodec": "h264", "acodec": "aac", "format_note": "Download video, watermarked", "protocol": "https", "_path": "tt_download_128k.mp4"},
            {"format_id": "bytevc1_540p_331608-0", "ext": "mp4", "width": 576, "height": 1024, "vcodec": "h265", "acodec": "aac", "tbr": 331, "protocol": "https", "_path": "tt_hevc_32k.mp4"},
            {"format_id": "bytevc1_540p_331608-1", "ext": "mp4", "width": 576, "height": 1024, "vcodec": "h265", "acodec": "aac", "tbr": 331, "protocol": "https", "_path": "tt_hevc_32k.mp4"},
            {"format_id": "h264_540p_989516-0", "ext": "mp4", "width": 576, "height": 1024, "vcodec": "h264", "acodec": "aac", "tbr": 989, "protocol": "https", "_path": "tt_h264_32k.mp4"},
        ]}}

    # --- Error cases
    catalog["https://www.youtube.com/watch?v=vkprivate00"] = {"error": "private"}
    catalog["https://www.facebook.com/watch/?v=1000000000000001"] = {"error": "unavailable"}
    catalog["https://www.tiktok.com/@vidkeep/video/7000000000000000099"] = {"error": "blocked_by_platform", "temporary": True}

    with open(P("catalog.json"), "w", encoding="utf-8") as fh:
        json.dump(catalog, fh, ensure_ascii=False, indent=1)
    print(f"wrote {len(catalog)} catalog entries to {P('catalog.json')}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "samples")
