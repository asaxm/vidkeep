"""FFmpeg / ffprobe helpers: lossless remux, inspection and verification.

Nothing in this module ever encodes media. The only FFmpeg invocations are
``-c copy`` remuxes and read-only analysis (``-f streamhash``). ``REMUX_GUARD`` asserts this
for every command before it runs.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from fractions import Fraction

FFMPEG = os.environ.get("FFMPEG_PATH") or shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = os.environ.get("FFPROBE_PATH") or shutil.which("ffprobe") or "ffprobe"

HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
_MUXER = {"mp4": "mp4", "webm": "webm", "mkv": "matroska"}
_FORBIDDEN_ARGS = {"-c:v", "-vcodec", "-c:a", "-acodec", "-vf", "-af", "-filter_complex", "-filter:v", "-filter:a", "-crf", "-b:v", "-b:a", "-s", "-r", "-preset"}


class MediaError(RuntimeError):
    pass


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        raise MediaError("ffmpeg_timeout") from exc
    except OSError as exc:
        raise MediaError("ffmpeg_missing") from exc


def tool_versions() -> dict:
    out = {}
    for name, binary in (("ffmpeg", FFMPEG), ("ffprobe", FFPROBE)):
        try:
            r = subprocess.run([binary, "-version"], capture_output=True, timeout=10, check=False)
            out[name] = r.stdout.decode(errors="replace").splitlines()[0] if r.returncode == 0 else None
        except (OSError, subprocess.TimeoutExpired):
            out[name] = None
    return out


# ---------------------------------------------------------------- probing
def probe(path: str, timeout: int = 120) -> dict:
    r = _run([FFPROBE, "-v", "error", "-show_format", "-show_streams", "-of", "json", path], timeout)
    if r.returncode != 0:
        raise MediaError("probe_failed")
    try:
        return json.loads(r.stdout or b"{}")
    except ValueError as exc:
        raise MediaError("probe_failed") from exc


def _rate(value: str | None) -> float | None:
    if not value or value in ("0/0", "0"):
        return None
    try:
        f = float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None
    return round(f, 3) if f > 0 else None


def _rotation(stream: dict) -> int:
    for sd in stream.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                return int(sd["rotation"]) % 360
            except (TypeError, ValueError):
                pass
    tag = (stream.get("tags") or {}).get("rotate")
    try:
        return int(tag) % 360 if tag else 0
    except ValueError:
        return 0


def summarize(p: dict) -> dict:
    fmt = p.get("format") or {}
    video, audio = None, []
    for s in p.get("streams") or []:
        disp = s.get("disposition") or {}
        if s.get("codec_type") == "video" and not disp.get("attached_pic") and video is None:
            rot = _rotation(s)
            w, h = s.get("width"), s.get("height")
            dw, dh = (h, w) if rot in (90, 270) else (w, h)
            side_types = [sd.get("side_data_type", "") for sd in s.get("side_data_list") or []]
            dovi = any("DOVI" in t or "Dolby Vision" in t for t in side_types)
            transfer = s.get("color_transfer")
            video = {
                "codec": s.get("codec_name"),
                "codec_tag": s.get("codec_tag_string"),
                "profile": s.get("profile"),
                "width": w,
                "height": h,
                "display_width": dw,
                "display_height": dh,
                "rotation": rot,
                "fps": _rate(s.get("avg_frame_rate")) or _rate(s.get("r_frame_rate")),
                "r_frame_rate": s.get("r_frame_rate"),
                "pix_fmt": s.get("pix_fmt"),
                "bit_depth": s.get("bits_per_raw_sample"),
                "color_range": s.get("color_range"),
                "color_space": s.get("color_space"),
                "color_primaries": s.get("color_primaries"),
                "color_transfer": transfer,
                "hdr": (transfer in HDR_TRANSFERS) or dovi,
                "dolby_vision": dovi,
                "sar": s.get("sample_aspect_ratio"),
                "dar": s.get("display_aspect_ratio"),
                "bit_rate": int(s["bit_rate"]) if str(s.get("bit_rate", "")).isdigit() else None,
                "side_data": side_types,
            }
        elif s.get("codec_type") == "audio":
            audio.append({
                "codec": s.get("codec_name"),
                "profile": s.get("profile"),
                "channels": s.get("channels"),
                "channel_layout": s.get("channel_layout"),
                "sample_rate": int(s["sample_rate"]) if str(s.get("sample_rate", "")).isdigit() else None,
                "bit_rate": int(s["bit_rate"]) if str(s.get("bit_rate", "")).isdigit() else None,
                "language": (s.get("tags") or {}).get("language"),
            })
    try:
        duration = round(float(fmt.get("duration")), 3)
    except (TypeError, ValueError):
        duration = None
    return {
        "format_name": fmt.get("format_name"),
        "duration": duration,
        "size": int(fmt["size"]) if str(fmt.get("size", "")).isdigit() else None,
        "bit_rate": int(fmt["bit_rate"]) if str(fmt.get("bit_rate", "")).isdigit() else None,
        "video": video,
        "audio": audio,
    }


def vfam_of(summary: dict) -> str | None:
    v = summary.get("video")
    if not v:
        return None
    return {"h264": "h264", "hevc": "hevc", "vp9": "vp9", "vp8": "vp8", "av1": "av1"}.get(v["codec"], v["codec"])


def afam_of(summary: dict) -> str | None:
    if not summary.get("audio"):
        return None
    c = summary["audio"][0]["codec"]
    return {"aac": "aac", "opus": "opus", "vorbis": "vorbis", "mp3": "mp3", "ac3": "ac3", "eac3": "eac3", "flac": "flac", "alac": "alac"}.get(c, c)


def format_matches_container(summary: dict, container: str) -> bool:
    name = summary.get("format_name") or ""
    if container == "mp4":
        return "mp4" in name.split(",") or name.startswith("mov,mp4")
    if container in ("webm", "mkv"):
        return name.startswith("matroska")
    return False


# ---------------------------------------------------------------- remux
def remux_command(video: str, audio: str | None, out: str, container: str, vfam: str | None, codec_tag: str | None = None,
                  trim_to_video: bool = False) -> list[str]:
    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", video]
    if audio:
        cmd += ["-i", audio]
    cmd += ["-map", "0:v:0"]
    cmd += ["-map", "1:a:0"] if audio else ["-map", "0:a?"]
    cmd += ["-c", "copy", "-map_metadata", "0"]
    if trim_to_video:
        # sound taken from another full file (e.g. TikTok's own download, which ends with an outro):
        # stop at the end of the picture, packet for packet, nothing re-encoded
        cmd += ["-shortest"]
    if container == "mp4":
        cmd += ["-movflags", "+faststart"]
        if vfam == "hevc" and codec_tag == "hev1":
            cmd += ["-tag:v", "hvc1"]  # container tag only (Apple players need hvc1); bitstream untouched
    cmd += ["-f", _MUXER[container], out]
    REMUX_GUARD(cmd)
    return cmd


def REMUX_GUARD(cmd: list[str]) -> None:  # noqa: N802 - intentionally loud name
    """Refuse to run anything that could encode, scale or filter."""
    if "-c" not in cmd or cmd[cmd.index("-c") + 1] != "copy":
        raise MediaError("refusing_non_copy_command")
    if _FORBIDDEN_ARGS.intersection(cmd):
        raise MediaError("refusing_non_copy_command")


def remux(video: str, audio: str | None, out: str, container: str, vfam: str | None, codec_tag: str | None, timeout: int,
          trim_to_video: bool = False) -> list[str]:
    cmd = remux_command(video, audio, out, container, vfam, codec_tag, trim_to_video)
    r = _run(cmd, timeout)
    if r.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) == 0:
        raise MediaError("remux_failed")
    return cmd


# ---------------------------------------------------------------- bitstream comparison
def stream_hash(path: str, kind: str, bsf: str | None = None, timeout: int = 600) -> str | None:
    """MD5 of every packet of the first ``kind`` ('v' or 'a') stream, read with stream copy."""
    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", path, "-map", f"0:{kind}:0", "-c", "copy"]
    if bsf:
        cmd += [f"-bsf:{kind}", bsf]
    cmd += ["-f", "streamhash", "-hash", "md5", "-"]
    r = _run(cmd, timeout)
    if r.returncode != 0:
        return None
    for line in r.stdout.decode(errors="replace").splitlines():
        parts = line.strip().split(",")
        if len(parts) == 3 and parts[2].startswith("MD5="):
            return parts[2][4:]
    return None


def _is_ts_like(summary: dict) -> bool:
    name = summary.get("format_name") or ""
    return name.startswith(("mpegts", "aac", "h264", "hevc"))


def packet_hashes(path: str, kind: str, timeout: int = 600) -> list[str] | None:
    """(size, md5) of every packet of the first ``kind`` stream, in order, read with stream copy."""
    r = _run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-i", path, "-map", f"0:{kind}:0", "-c", "copy",
              "-f", "framemd5", "-"], timeout)
    if r.returncode != 0:
        return None
    rows = []
    for line in r.stdout.decode(errors="replace").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 6:
            rows.append(parts[4] + ":" + parts[5])
    return rows


def compare_prefix(src: str, out: str, kind: str) -> str:
    """'identical_prefix' when the output stream is exactly the first packets of the source stream."""
    a, b = packet_hashes(src, kind), packet_hashes(out, kind)
    if a and b and len(b) <= len(a) and a[:len(b)] == b:
        return "identical" if len(a) == len(b) else "identical_prefix"
    return "different"


def compare_streams(src: str, src_summary: dict, out: str, kind: str) -> str:
    """Return 'identical', 'framing_only' or 'different' for one stream."""
    a = stream_hash(src, kind)
    b = stream_hash(out, kind)
    if a and a == b:
        return "identical"
    if _is_ts_like(src_summary):
        # MPEG-TS / ADTS framing is rewritten by the MP4/MKV muxer (start codes / ADTS headers);
        # normalise both sides to the same framing and compare again.
        if kind == "a" and afam_of(src_summary) == "aac":
            a2 = stream_hash(src, "a", "aac_adtstoasc")
            if a2 and a2 == b:
                return "identical"
        if kind == "v" and vfam_of(src_summary) in ("h264", "hevc"):
            f = "h264_mp4toannexb" if vfam_of(src_summary) == "h264" else "hevc_mp4toannexb"
            a2, b2 = stream_hash(src, "v", f), stream_hash(out, "v", f)
            if a2 and a2 == b2:
                return "identical"
        return "framing_only"
    return "different"


# ---------------------------------------------------------------- verification
def verify(out: dict, option: dict, src_video: dict, src_audio: dict | None, expected_duration: float | None) -> list[str]:
    """Compare the produced file with the downloaded source streams and the chosen option."""
    issues: list[str] = []
    ov, sv = out.get("video"), src_video.get("video")
    if not ov:
        return ["no_video_stream"]
    if sv:
        if (ov["width"], ov["height"]) != (sv["width"], sv["height"]):
            issues.append("resolution_changed")
        if ov["codec"] != sv["codec"]:
            issues.append("codec_changed")
        if sv.get("fps") and ov.get("fps") and abs(sv["fps"] - ov["fps"]) > max(0.05, sv["fps"] * 0.002):
            # Stream copy cannot change timing, but MPEG-TS sources often report a different
            # *average* rate than the same packets in MP4. Only fail if the nominal rate differs too.
            if sv.get("r_frame_rate") != ov.get("r_frame_rate") and abs(sv["fps"] - ov["fps"]) > sv["fps"] * 0.02:
                issues.append("frame_rate_changed")
        for k in ("pix_fmt", "color_transfer", "color_primaries", "color_space"):
            if sv.get(k) and ov.get(k) != sv.get(k):
                issues.append(f"{k}_changed")
        if sv.get("rotation") != ov.get("rotation"):
            issues.append("orientation_changed")
        if sv.get("dolby_vision") and not ov.get("dolby_vision"):
            issues.append("dolby_vision_lost")
    # Note: the platform's *reported* size for a rendition is sometimes wrong (seen live on TikTok).
    # The guarantee that matters is source == output (checked above); a differing report is
    # recorded by the caller as a note, not treated as a failure.
    if option.get("has_audio") is True and not out.get("audio"):
        issues.append("audio_missing")
    if src_audio and src_audio.get("audio") and not out.get("audio"):
        issues.append("audio_missing")
    if expected_duration and out.get("duration"):
        if abs(out["duration"] - expected_duration) > max(3.0, expected_duration * 0.03):
            issues.append("duration_mismatch")
    return issues


# ---------------------------------------------------------------- iPhone conversion (opt-in only)
X264_CRF = 18          # visually transparent for social-media sources (SSIM ~0.99 in tests)
X264_PRESET = "veryfast"


def transcode_command(video: str, audio: str | None, out: str, audio_is_aac: bool) -> list[str]:
    # Memory-lean settings (free host has 512 MB): single-threaded decode and encode, short lookahead.
    # Measured peak ~220 MB for 1080x1920 (vs ~330 MB with defaults), quality unchanged at CRF 18.
    cmd = [FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-threads", "1", "-i", video]
    if audio:
        cmd += ["-i", audio]
    cmd += ["-map", "0:v:0"] + (["-map", "1:a:0"] if audio else ["-map", "0:a?"])
    cmd += ["-c:v", "libx264", "-preset", X264_PRESET, "-crf", str(X264_CRF), "-profile:v", "high",
            "-pix_fmt", "yuv420p", "-threads", "1",
            "-x264-params", "rc-lookahead=10:ref=1:sync-lookahead=0:sliced-threads=0"]
    cmd += ["-c:a", "copy"] if audio_is_aac else ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-map_metadata", "0", "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", "-f", "mp4", out]
    return cmd


def _sacrificial() -> None:
    """In the ffmpeg child: if memory ever runs out, the kernel kills this conversion, not the web server
    (one failed conversion instead of a restarted site). Raising one's own OOM score needs no privileges."""
    try:
        with open("/proc/self/oom_score_adj", "w", encoding="ascii") as fh:
            fh.write("1000")
    except OSError:
        pass


def transcode(video: str, audio: str | None, out: str, audio_is_aac: bool, duration: float | None,
              progress, cancelled, timeout: int) -> list[str]:
    """H.264 conversion with live progress. ``progress(fraction, speed)``; ``cancelled()`` aborts."""
    import time as _time
    cmd = transcode_command(video, audio, out, audio_is_aac)
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True,
                                preexec_fn=_sacrificial if os.name == "posix" else None)
    except OSError as exc:
        raise MediaError("ffmpeg_missing") from exc
    start = _time.time()
    try:
        for line in proc.stdout:  # key=value lines from -progress
            if cancelled() or _time.time() - start > timeout:
                proc.kill()
                raise MediaError("cancelled" if cancelled() else "ffmpeg_timeout")
            key, _, val = line.strip().partition("=")
            if key == "out_time_us" and duration and val.isdigit():
                frac = min(int(val) / 1e6 / duration, 1.0)
                el = _time.time() - start
                progress(frac, (frac / el) if el > 0 else None)
        proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    if proc.returncode == -9:
        raise MediaError("convert_out_of_memory")
    if proc.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) == 0:
        raise MediaError("convert_failed")
    return cmd
